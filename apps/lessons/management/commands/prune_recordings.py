"""Dars yozuvlarining ortiqcha fayllarini tozalaydi (diskni bo'shatish).

    python manage.py prune_recordings                 # faqat HISOBOT: nima qancha joy bo'shatadi (hech narsa o'chmaydi)
    python manage.py prune_recordings --apply         # xom video/audio qismlarni o'chiradi
    python manage.py prune_recordings --apply --drop-webm   # + MP4 tayyor bo'lgan yozuvlarning asl WebM faylini ham

Xavfsizlik qoidalari (har bir o'chirishdan oldin tekshiriladi):
  - faqat TAYYOR (completed) yozuvlar va faqat `--older-than-days` (standart 7) kundan eski;
  - birlashtirish ogohlantirishi (`merge_warning`) bor yozuvga umuman tegilmaydi — xom qismlar yagona to'liq nusxa bo'lishi mumkin;
  - xom qismlar: yakuniy birlashtirilgan fayl diskda bor va bo'sh emas bo'lsagina;
  - asl WebM: MP4/M4A nusxa diskda bor, bo'sh emas va ffprobe uni o'qiy olsagina (yozuv MP4 bilan ko'rsatiladi);
  - ikkala holda ham qoladigan fayl o'chiriladigan manbadan sezilarli qisqa bo'lmasin (qisqa bo'lsa `merge_warning` ga yoziladi).
Yozuv bazada qoladi (file_name o'zgarmaydi), ko'rsatish MP4 ga o'tadi (`lessons.services._recording_path`).
"""
import logging
import subprocess
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.lessons.models import LessonRecording
from apps.live.services import _is_mp4_at, _media_duration, _mp4_documents

logger = logging.getLogger('apps')


def _size(path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _usable(path) -> bool:
    return _size(path) > 0


def _readable(path) -> bool:
    """MP4/M4A haqiqatan o'qiladimi (davomiyligi bor) — ffprobe bilan."""
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1:nk=1', str(path)],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    try:
        return result.returncode == 0 and float(result.stdout.strip()) > 0
    except ValueError:
        return False


SHORT_TOLERANCE_SECONDS = 5.0


def _source_duration(path) -> float | None:
    """Asl fayl davomiyligi. Telefon har bo'lakni alohida MP4 qilib yuborgan bo'lsa ular bitta faylda ketma-ket turadi va
    `ffprobe` faqat birinchisini ko'radi, shuning uchun hujjatlar alohida o'lchanib qo'shiladi."""
    if not _is_mp4_at(path, 0):
        return _media_duration(path)
    size = _size(path)
    offsets, _whole = _mp4_documents(path, 0, size)
    if len(offsets) < 2:
        return _media_duration(path)
    ends = [*offsets[1:], size]
    return sum(_media_duration(f'subfile,,start,{a},end,{b},,:{path}') or 0.0 for a, b in zip(offsets, ends))


def _shortfall(copy, sources) -> str:
    """`copy` manbalarning eng qisqasidan ham sezilarli qisqa bo'lsa — sababi, aks holda ''. ffmpeg buzilgan joyda to'xtab,
    muvaffaqiyat kodi bilan chala fayl qoldirishi mumkin. Manba davomiyligi aniqlanmasa taqqoslab bo'lmaydi ('')."""
    needed = [seconds for seconds in map(_source_duration, sources) if seconds]
    if not needed:
        return ''
    need = min(needed)
    have = _media_duration(copy) or 0.0
    if have >= need - max(SHORT_TOLERANCE_SECONDS, need * 0.02):
        return ''
    return f"{copy.name} manbadan qisqa ({have:.0f} s / {need:.0f} s), asl fayllar saqlandi"


def _safe_to_drop(recording, copy, sources, apply: bool) -> bool:
    """Qisqa chiqqan bo'lsa sabab `merge_warning` ga yoziladi: fayllar saqlanadi va admin xabar oladi."""
    try:
        problem = _shortfall(copy, sources)
    except (OSError, subprocess.SubprocessError):
        logger.exception('recording %s: davomiylikni tekshirib bo\'lmadi, fayllar saqlandi', recording.pk)
        return False
    if not problem:
        return True
    logger.error('recording %s: %s', recording.pk, problem)
    if apply:
        LessonRecording.objects.filter(pk=recording.pk, merge_warning='').update(merge_warning=problem)
    return False


class Command(BaseCommand):
    help = "Dars yozuvlarining ortiqcha fayllarini (xom qismlar, ixtiyoriy — asl WebM) o'chiradi; standart — faqat hisobot."

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help="Haqiqatan o'chirish (usiz — faqat hisobot)")
        parser.add_argument('--drop-webm', action='store_true', help="MP4 tayyor yozuvlarning asl WebM faylini ham o'chirish")
        parser.add_argument('--older-than-days', type=int, default=7, help="Faqat shuncha kundan eski yozuvlar (standart 7)")

    def handle(self, *args, **options):
        root = settings.RECORDINGS_DIR
        cutoff = timezone.now() - timedelta(days=options['older_than_days'])
        raw_bytes = webm_bytes = raw_files = webm_files = kept = 0
        queryset = LessonRecording.objects.filter(status=LessonRecording.Status.COMPLETED, updated_at__lt=cutoff)
        for recording in queryset.iterator():
            if recording.merge_warning:
                kept += 1
                continue
            final = root / recording.file_name if recording.file_name else None
            if options['drop_webm'] and recording.mp4_file_name and not recording.mp4_error:
                mp4 = root / recording.mp4_file_name
                if final is not None and _usable(final) and _usable(mp4) and _readable(mp4):
                    if not _safe_to_drop(recording, mp4, [final], options['apply']):
                        kept += 1
                        continue
                    webm_bytes += _size(final)
                    webm_files += 1
                    if options['apply']:
                        final.unlink(missing_ok=True)
                    final = mp4  # xom qismlar uchun "yakuniy fayl" endi MP4
            if final is None or not _usable(final):
                continue  # yakuniy fayl yo'q — xom qismlar yagona nusxa bo'lishi mumkin, tegmaymiz
            raw = [
                root / name for name in (recording.video_file_name, recording.audio_file_name)
                # bir qism yakuniy fayl sifatida ishlatilgan bo'lishi mumkin — tegmaymiz
                if name and name not in (recording.file_name, recording.mp4_file_name)
            ]
            raw = [path for path in raw if path.exists() and path != final]
            if raw and not _safe_to_drop(recording, final, raw, options['apply']):
                kept += 1
                continue
            for path in raw:
                raw_bytes += _size(path)
                raw_files += 1
                if options['apply']:
                    path.unlink(missing_ok=True)

        verb = "o'chirildi" if options['apply'] else "o'chirilishi mumkin"
        gib = 1024 ** 3
        self.stdout.write(f'Xom video/audio qismlar: {raw_files} ta, {raw_bytes / gib:.2f} GB {verb}')
        if options['drop_webm']:
            self.stdout.write(f'Asl WebM (MP4 tayyor): {webm_files} ta, {webm_bytes / gib:.2f} GB {verb}')
        if kept:
            self.stdout.write(f"Birlashtirish ogohlantirishi bor yozuvlar: {kept} ta, fayllari saqlab qolindi")
        if not options['apply']:
            self.stdout.write("Bu faqat hisobot. Haqiqatan o'chirish uchun --apply qo'shing.")
