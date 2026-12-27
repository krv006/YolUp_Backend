"""Dars yozuvi server tomonda: LiveKit Egress (2026-12-24).

Avval yozuvni faqat o'qituvchining kompyuterdagi brauzeri yozib yuborardi: telefondagi ilovadan o'tkazilgan darslar
umuman yozilmasdi. Endi (`RECORDING_EGRESS=1` bo'lsa) MEDIA serverdagi Egress xizmati xonani o'zi yozadi: hamma ishtirokchi
ovozi va asosiy ekran (`speaker` ko'rinishi: ekran ulashilsa o'sha, bo'lmasa gapirayotgan odam), to'g'ridan-to'g'ri MP4
(H.264 + AAC) — iOS uchun alohida o'girish shart emas. Qurilmaga, o'qituvchi brauzeriga va uning internetiga bog'liq emas.

Oqim:
  - o'qituvchi jonli darsga kirganda (`ensure_started_soon`) va har 30 soniyada (`sync`) — xonada odam bo'lsa va faol
    Egress yo'q bo'lsa, yangisi boshlanadi. Xona yopilib qayta ochilsa (o'qituvchi chiqib, qaytib kirsa) yangi qism yoziladi;
  - dars tugaganda (`stop`) Egress to'xtatiladi, `sync` qismlarni bitta faylga ulaydi (`-c copy`, qayta kodlashsiz),
    yozuvni tayyor qiladi va guruhga e'lon qiladi.

Yozish-yozmaslikni o'qituvchi tanlaydi (`Lesson.record_mode`, `recording.py`); dars davomida to'xtatib, qayta boshlash mumkin.

Brauzer yozuvi zaxira: Egress fayl bermasa (xizmat ishlamadi), brauzer yuborgan bo'laklar avvalgidek birlashtiriladi.
Egress kutilayotgan paytda brauzer bo'laklari birlashtirilmaydi (ikki marta CPU sarflamaslik va bir-birini bosib
ketmaslik uchun) — `waiting()`.

Fayllar `RECORDINGS_DIR/egress/` papkasida: `prune_orphan_recordings` faqat ildiz papkaga qaraydi, yozilayotgan qismga tegmaydi.
Yakuniy fayl `file_name` da, `mp4_file_name` bo'sh qoladi (fayl o'zi MP4; aks holda `prune_recordings --drop-webm` uni "asl
WebM" deb o'chirib yuborardi).
"""
import asyncio
import logging
import subprocess
import time
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.lessons.models import Lesson, LessonRecording

logger = logging.getLogger('apps')

SUBDIR = 'egress'
# O'qituvchi tokeni olingach xona LiveKit'da hali yaratilmagan bo'lishi mumkin: shuncha soniyadan keyin qayta urinadi
START_DELAYS = (3, 7, 15)
START_LOCK_SECONDS = 45      # bir xona uchun ikki jarayon bir vaqtda ikkita Egress boshlamasin
FILE_IDLE_SECONDS = 30       # qism fayli shuncha vaqt o'zgarmasa — yozish tugagan
STOP_AFTER = timedelta(seconds=20)      # dars tugagach hamon faol Egress shundan keyin majburan to'xtatiladi
GIVE_UP_AFTER = timedelta(minutes=15)   # LiveKit javob bermasa ham shundan keyin bor fayl bilan yakunlanadi


def enabled() -> bool:
    return bool(getattr(settings, 'RECORDING_EGRESS', False))


def waiting(recording) -> bool:
    """Bu yozuv uchun Egress qismlari bor va hali yakunlanmagan — brauzer bo'laklarini birlashtirish kutadi."""
    return bool(recording.egress_files) and recording.egress_done_at is None


def wanted(lesson: Lesson) -> bool:
    """Server bu darsni yozsinmi. O'qituvchi tanlagan bo'lsa — shu; mijoz hali so'ramaydigan (eski) bo'lsa — ha."""
    return lesson.record_mode in ('', Lesson.RecordMode.ON)


def _client():
    from livekit.api import LiveKitAPI

    from .services import _livekit_http_url

    return LiveKitAPI(url=_livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET)


async def _active(client, room_name: str) -> list:
    from livekit.protocol.egress import EgressStatus, ListEgressRequest

    live = (EgressStatus.EGRESS_STARTING, EgressStatus.EGRESS_ACTIVE, EgressStatus.EGRESS_ENDING)
    result = await client.egress.list_egress(ListEgressRequest(room_name=room_name, active=True))
    return [item for item in result.items if item.status in live]


async def _rooms_with_people(client) -> set:
    from livekit.protocol.room import ListRoomsRequest

    result = await client.room.list_rooms(ListRoomsRequest())
    return {room.name for room in result.rooms if room.num_participants > 0}


def _request(room_name: str, filepath: str):
    from livekit.protocol.egress import EncodedFileOutput, EncodedFileType, EncodingOptions, RoomCompositeEgressRequest

    return RoomCompositeEgressRequest(
        room_name=room_name,
        layout=settings.EGRESS_LAYOUT,
        file_outputs=[EncodedFileOutput(file_type=EncodedFileType.MP4, filepath=filepath)],
        advanced=EncodingOptions(
            width=settings.EGRESS_WIDTH, height=settings.EGRESS_HEIGHT, framerate=settings.EGRESS_FRAMERATE,
            video_bitrate=settings.EGRESS_VIDEO_BITRATE, audio_bitrate=settings.EGRESS_AUDIO_BITRATE,
        ),
    )


def ensure_started(lesson_id, *, rooms: set | None = None) -> bool:
    """Jonli darsda faol Egress bo'lmasa (va xonada odam bo'lsa) yangisini boshlaydi. Qaytaradi: yangi boshlandimi.
    LiveKit xatosi chaqiruvchiga ko'tarilmaydi."""
    if not enabled():
        return False
    lesson = Lesson.objects.filter(pk=lesson_id, status=Lesson.Status.LIVE).first()
    if lesson is None or not wanted(lesson):
        return False
    if not cache.add(f'egress:start:{lesson.pk}', 1, START_LOCK_SECONDS):
        return False
    started = None
    try:
        started = asyncio.run(_start(lesson, rooms))
    except Exception as exc:  # noqa: BLE001 — Egress yoki LiveKit ishlamasa dars davom etadi, zaxira — brauzer yozuvi
        logger.warning('egress: %s uchun boshlab bo\'lmadi: %s', lesson.room_name, exc)
    finally:
        if not started:
            cache.delete(f'egress:start:{lesson.pk}')  # boshlanmadi (xona hali yo'q yoki eski qism yopilyapti) — keyingi urinish kutmasin
    if not started:
        return False
    egress_id, name = started
    with transaction.atomic():
        recording, _created = LessonRecording.objects.select_for_update().get_or_create(lesson=lesson)
        recording.egress_files = [*(recording.egress_files or []), {
            'id': egress_id, 'file': name, 'started_at': timezone.now().isoformat(),
        }]
        recording.egress_id = egress_id
        recording.egress_done_at = None
        fields = ['egress_files', 'egress_id', 'egress_done_at', 'updated_at']
        if recording.status == LessonRecording.Status.PENDING:
            recording.status = LessonRecording.Status.RECORDING  # dars kartasida REC belgisi
            fields.append('status')
        recording.save(update_fields=fields)
    logger.info('egress: %s yozilmoqda (%s)', lesson.room_name, egress_id)
    lesson.refresh_from_db(fields=['record_mode'])
    if not wanted(lesson):  # boshlanayotgan paytda o'qituvchi "yozilmasin" dedi
        apply_off(lesson.pk)
        return False
    from . import recording as recording_control

    recording_control.broadcast(lesson)
    return True


async def _start(lesson: Lesson, rooms: set | None):
    client = _client()
    try:
        if rooms is None:
            rooms = await _rooms_with_people(client)
        if lesson.room_name not in rooms:
            return None  # xona hali ochilmagan yoki bo'sh — keyinroq
        if await _active(client, lesson.room_name):
            return False
        name = f'{SUBDIR}/{lesson.room_name}-{int(time.time())}.mp4'
        info = await client.egress.start_room_composite_egress(
            _request(lesson.room_name, f'{settings.EGRESS_OUTPUT_PREFIX.rstrip("/")}/{name}'))
        return info.egress_id, name
    finally:
        await client.aclose()


def ensure_started_soon(lesson_id) -> None:
    """O'qituvchi darsga kirdi: xona LiveKit'da paydo bo'lishini kutib, Egress'ni boshlaydi (fonda chaqiriladi)."""
    for delay in START_DELAYS:
        time.sleep(delay)
        if ensure_started(lesson_id):
            return
        recording = LessonRecording.objects.filter(lesson_id=lesson_id).only('egress_id', 'egress_done_at').first()
        if recording is not None and recording.egress_id and recording.egress_done_at is None:
            return  # allaqachon yozilmoqda


def stop(room_name: str) -> int:
    """Xonadagi faol Egress'larni to'xtatadi (fayl yopiladi). Qaytaradi: nechtasi to'xtatildi."""
    if not enabled():
        return 0
    try:
        return asyncio.run(_stop_active(room_name))
    except Exception as exc:  # noqa: BLE001
        logger.warning('egress: %s ni to\'xtatib bo\'lmadi: %s', room_name, exc)
        return 0


async def _stop_active(room_name: str) -> int:
    from livekit.protocol.egress import EgressStatus, StopEgressRequest

    client = _client()
    try:
        items = [item for item in await _active(client, room_name) if item.status != EgressStatus.EGRESS_ENDING]
        for item in items:
            await client.egress.stop_egress(StopEgressRequest(egress_id=item.egress_id))
        return len(items)
    finally:
        await client.aclose()


def start_now(lesson_id) -> None:
    """O'qituvchi "Boshlash" ni bosdi: darhol, xona hali tayyor bo'lmasa — bir necha soniyadan keyin."""
    if not ensure_started(lesson_id):
        ensure_started_soon(lesson_id)


def apply_off(lesson_id) -> bool:
    """O'qituvchi yozuvni to'xtatdi: faol Egress yopiladi, yozilgan qism saqlanadi (dars tugagach yozuvga kiradi).
    LiveKit javob bermasa `egress_id` tozalanmaydi va `sync` qayta urinadi. Qaytaradi: to'xtatildimi."""
    lesson = Lesson.objects.filter(pk=lesson_id).first()
    if lesson is None or wanted(lesson) or not enabled():
        return False
    try:
        asyncio.run(_stop_active(lesson.room_name))
    except Exception as exc:  # noqa: BLE001
        logger.warning('egress: %s yozuvini to\'xtatib bo\'lmadi, qayta uriniladi: %s', lesson.room_name, exc)
        return False
    LessonRecording.objects.filter(lesson=lesson).exclude(egress_id='').update(egress_id='', updated_at=timezone.now())
    cache.delete(f'egress:start:{lesson.pk}')  # o'qituvchi fikridan qaytsa kutib qolmasin
    lesson.refresh_from_db(fields=['record_mode'])
    if wanted(lesson):  # to'xtatilayotganda yana "Boshlash" bosildi
        ensure_started_soon(lesson.pk)
        return False
    from . import recording as recording_control

    recording_control.broadcast(lesson)
    return True


def _concat(parts: list, output) -> bool:
    listing = output.with_suffix('.txt')
    listing.write_text(''.join(f"file '{p.as_posix()}'\n" for p in parts), encoding='utf-8')
    try:
        result = subprocess.run(
            ['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', str(listing),
             '-c', 'copy', '-movflags', '+faststart', str(output)],
            capture_output=True, timeout=3600,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.error('egress: qismlarni ulab bo\'lmadi: %s', exc)
        return False
    finally:
        listing.unlink(missing_ok=True)
    total = sum(p.stat().st_size for p in parts)
    ok = result.returncode == 0 and output.exists() and output.stat().st_size >= total * 0.9
    if not ok:
        logger.error('egress: ffmpeg concat xatosi: %s', result.stderr.decode(errors='replace')[-500:])
        output.unlink(missing_ok=True)
    return ok


def finalize(recording) -> bool:
    """Egress qismlaridan yakuniy faylni yig'adi va yozuvni tayyor qiladi. Qaytaradi: Egress fayli ishlatildimi.
    Fayl bo'lmasa — Egress tugagan deb belgilanadi, brauzer bo'laklari (bo'lsa) odatdagidek birlashtiriladi."""
    root = settings.RECORDINGS_DIR
    parts = [root / item['file'] for item in recording.egress_files or [] if item.get('file')]
    parts = [p for p in parts if p.exists() and p.stat().st_size > 0]
    now = timezone.now()
    if not parts:
        LessonRecording.objects.filter(pk=recording.pk).update(egress_done_at=now)
        logger.warning('egress: %s uchun fayl yo\'q, brauzer yozuviga qaytiladi', recording.lesson.room_name)
        if settings.RECORDINGS_LOCAL:
            from .services import maybe_start_merge

            maybe_start_merge(recording.lesson_id)
        return False
    warning = ''
    if len(parts) == 1:
        final = parts[0]
    else:
        final = root / SUBDIR / f'{recording.lesson.room_name}.mp4'
        if _concat(parts, final):
            for part in parts:
                part.unlink(missing_ok=True)
        else:
            final = max(parts, key=lambda p: p.stat().st_size)
            warning = f"egress: {len(parts)} ta qismni ulab bo'lmadi, eng uzuni olindi (qolganlari {SUBDIR}/ da)"
    fields = {
        'file_name': final.relative_to(root).as_posix(), 'mp4_file_name': '', 'mp4_error': '', 'convert_required': False,
        'status': LessonRecording.Status.COMPLETED, 'error': '', 'egress_done_at': now, 'updated_at': now,
    }
    if warning:
        fields['merge_warning'] = '; '.join(filter(None, [recording.merge_warning, warning]))
    LessonRecording.objects.filter(pk=recording.pk).update(**fields)
    recording.refresh_from_db()
    from .services import _announce_recording_ready

    _announce_recording_ready(recording)
    logger.info('egress: %s yozuvi tayyor (%s)', recording.lesson.room_name, recording.file_name)
    return True


def _idle(recording, now_ts: float) -> bool:
    root = settings.RECORDINGS_DIR
    for item in recording.egress_files or []:
        path = root / item.get('file', '')
        if path.is_file() and now_ts - path.stat().st_mtime < FILE_IDLE_SECONDS:
            return False
    return True


def sync(*, now=None) -> dict:
    """Davriy (har 30 soniya, fayllar turgan serverda): jonli darslarda yozuvni boshlaydi, tugagan darslarnikini yakunlaydi.
    Qaytaradi: `{started, stopped, finalized}`."""
    report = {'started': 0, 'stopped': 0, 'finalized': 0}
    if not enabled() or not settings.RECORDINGS_LOCAL:
        return report
    now = now or timezone.now()
    folder = settings.RECORDINGS_DIR / SUBDIR
    if not folder.is_dir():
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o777)  # Egress konteyneri root emas — papkaga yoza olsin

    live = list(Lesson.objects.filter(status=Lesson.Status.LIVE, record_mode__in=('', Lesson.RecordMode.ON)).values_list('pk', flat=True))
    # O'qituvchi to'xtatgan, lekin LiveKit o'sha payt javob bermagan yozuvlar
    unwanted = (
        LessonRecording.objects.filter(lesson__status=Lesson.Status.LIVE, egress_done_at__isnull=True)
        .exclude(egress_id='').exclude(lesson__record_mode__in=('', Lesson.RecordMode.ON)).values_list('lesson_id', flat=True)
    )
    for lesson_id in list(unwanted):
        report['stopped'] += apply_off(lesson_id)
    if live:
        async def _rooms():
            client = _client()
            try:
                return await _rooms_with_people(client)
            finally:
                await client.aclose()

        try:
            rooms = asyncio.run(_rooms())
        except Exception as exc:  # noqa: BLE001
            logger.warning('egress: LiveKit xonalar ro\'yxatini bermadi: %s', exc)
            rooms = None
        if rooms is not None:
            for lesson_id in live:
                report['started'] += ensure_started(lesson_id, rooms=rooms)

    pending = (
        LessonRecording.objects.select_related('lesson', 'lesson__course')
        .filter(egress_done_at__isnull=True, lesson__status__in=(Lesson.Status.FINISHED, Lesson.Status.CANCELLED))
        .exclude(egress_files=[]).exclude(egress_files__isnull=True)
    )
    for recording in pending:
        ended = recording.ended_at or recording.updated_at
        try:
            active = asyncio.run(_count_active(recording.lesson.room_name))
        except Exception as exc:  # noqa: BLE001
            logger.warning('egress: %s holatini olib bo\'lmadi: %s', recording.lesson.room_name, exc)
            if now - ended < GIVE_UP_AFTER:
                continue
            active = 0
        if active:
            if now - ended >= STOP_AFTER:
                report['stopped'] += stop(recording.lesson.room_name)
            continue
        if not _idle(recording, now.timestamp()):
            continue
        finalize(recording)
        report['finalized'] += 1
    return report


async def _count_active(room_name: str) -> int:
    client = _client()
    try:
        return len(await _active(client, room_name))
    finally:
        await client.aclose()
