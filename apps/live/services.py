"""Live service layer — LiveKit token berish, davomat, diqqat tekshiruvi, share ruxsati."""
import asyncio
import logging
import os
import uuid
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from livekit.api import AccessToken, LiveKitAPI, ServerError, ServerErrorCode, UpdateParticipantRequest, VideoGrants
from livekit.protocol.models import ParticipantPermission, TrackSource
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import ParentChildLink, User
from apps.core import audit
from apps.lessons import services as lesson_services
from apps.lessons.models import AttentionCheck, Enrollment, FocusAlert, FocusEvent, Lesson, LessonBan

# O'qituvchi tokenidagi publish ruxsatlari (LiveKit `canPublishSources`)
TEACHER_PUBLISH_SOURCES = ('camera', 'microphone', 'screen_share', 'screen_share_audio')

ATTENTION_WINDOW_SEC = 15  # popup ekranda turadigan vaqt (EduTech.docx)
ATTENTION_GRACE_SEC = 8    # tarmoq kechikishi uchun qo'shimcha imkon
ATTENTION_EVERY_MIN = 24   # har ~24 daqiqaga bitta tekshiruv (2 soatlik dars = 5 ta)
ATTENTION_MIN_COUNT = 3
ATTENTION_MAX_COUNT = 8
ATTENTION_EDGE_SEC = 120   # dars boshi va oxiridagi 2 daqiqada tekshiruv yo'q
ATTENTION_SEGMENT_PAD = 0.15  # har bo'lakning chetidan 15% — qo'shni tekshiruvlar yaqin kelmasin

# Ulanish navbati (FIFO, cheklangan parallellik) — production'da o'lchangan
# (2026-09-02): bir darsga qisqa vaqt ichida ko'p o'quvchi ulansa, LiveKit'da
# CPU 5-8x portlaydi (har biri ICE/DTLS muzokarasini bir vaqtda boshlaydi).
# Bir vaqtda faqat _JOIN_QUEUE_BATCH_SIZE kishi ulansa, portlash deyarli
# yo'qoladi (sinovda: ~520% -> ~180%, ya'ni deyarli barqaror holat darajasi).
#
# DIQQAT: navbat DARS bo'yicha EMAS — butun server uchun BITTA (global).
# Sabab: LiveKit CPU'siga bitta darsning o'z ichidagi ulanishlari HAM,
# turli darslarning bir vaqtda boshlanishi HAM (masalan hammasi soat
# 18:00da) bir xil ta'sir qiladi — muhimi jami parallel muzokaralar soni,
# qaysi darsga tegishli ekani emas. Lesson-bo'yicha alohida navbat bitta
# darsni yaxshi silliqlaydi, lekin 150 ta TURLI dars bir vaqtda
# boshlansa, har birining BIRINCHI partiyasi baribir ustma-ust tushib
# qolar edi — global kalit buni ham qamrab oladi.
_JOIN_QUEUE_WINDOW_SECONDS = 15  # shu vaqt jim tursa navbat o'zi nolga qaytadi
_JOIN_QUEUE_BATCH_SIZE = 6
_JOIN_QUEUE_BATCH_INTERVAL_MS = 1200
# 2026-11-19 (haqiqiy hodisa): hisoblagich Redis'da MUDDATSIZ qolib ketgan edi (TTL -1, qiymat 3183) va har kirish uni
# oshirib, o'quvchilarga `join_delay_ms` = 636 000 (10+ daqiqa) berdi: sahifa "loading" da qotdi, LiveKit'ga ulanish
# umuman boshlanmadi. Sabab: Django `incr` kalit bor-yo'qligini tekshirib, KEYIN oshiradi; orada kalit tugasa, Redis INCR
# uni muddatsiz qayta yaratadi. Endi (1) qayta yaratilgan hisoblagichga muddat qo'yiladi, (2) mantiqsiz katta qiymat
# (haqiqiy portlashda ham 5 daqiqalik kutish = 1500 pozitsiya bir 15 soniyalik oynada bo'lmaydi) o'zini tiklaydi.
_JOIN_QUEUE_MAX_POSITION = 1500
# 2026-09-04: qat'iy CHEGARA (masalan 20s) ATAYLAB YO'Q — chegara qo'ysak,
# chegaraga yetgan HAMMASI o'sha nuqtaning o'zida (yoki hatto tasodifiy
# tarqatilgan tor oynada ham) zichlashib qolib, aynan oldini olishga
# harakat qilingan portlashning o'zini qayta yaratardi, faqat kechiktirilgan
# holda. Kechikish CHEKLANMAGAN o'sib boradi — bu safar HAR DOIM (N qancha
# katta bo'lmasin) xavfsiz tezlikda (6 kishi/1.2s, sinovda tasdiqlangan)
# ulanadi. Narxi: o'ta ekstremal portlashda (yuzlab kishi bir vaqtda) oxirgi
# kishi ancha kutishi mumkin — lekin server hech qachon xavf ostida qolmaydi.


def _compute_join_delay_ms() -> int:
    """FIFO navbat pozitsiyasini hisoblaydi (BUTUN SERVER bo'yicha, dars
    farqlanmaydi): kim OLDIN so'rasa, kichikroq pozitsiya oladi (Django
    keshining atomik `incr()`i — Redis'da bu haqiqatan atomik, poyga
    holati yo'q). Pozitsiya `_JOIN_QUEUE_BATCH_SIZE` kishilik
    partiyalarga bo'linadi, har partiya oldingisidan
    `_JOIN_QUEUE_BATCH_INTERVAL_MS` keyin ulanadi — CHEKLANMAGAN (qancha
    katta N bo'lmasin, bir xil xavfsiz tezlik saqlanadi). Kalit o'zi
    `_JOIN_QUEUE_WINDOW_SECONDS` jim turgach eskiradi — portlashsiz,
    kam-kam kelayotgan so'rovlarga deyarli tegilmaydi."""
    key = 'live:join_queue:global'
    try:
        position = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=_JOIN_QUEUE_WINDOW_SECONDS)
        position = 1
    else:
        if position == 1 or position > _JOIN_QUEUE_MAX_POSITION:
            # position == 1: INCR kalitni o'zi (muddatsiz) yaratdi, ya'ni orada eskirgan edi; katta qiymat: qotib qolgan
            # hisoblagich. Ikkalasida ham yangi oyna boshlaymiz (muddati bilan).
            cache.set(key, 1, timeout=_JOIN_QUEUE_WINDOW_SECONDS)
            position = 1
    return ((position - 1) // _JOIN_QUEUE_BATCH_SIZE) * _JOIN_QUEUE_BATCH_INTERVAL_MS


EARLY_START_WINDOW = timedelta(minutes=30)  # o'qituvchi darsni rejalashtirilgan vaqtdan ko'pi bilan shuncha oldin boshlay oladi


TOKEN_AFTER_END = timedelta(hours=2)   # dars rejalashtirilgan vaqtidan keyin ham token shuncha amal qiladi (cho'zilgan dars uchun zaxira)
TOKEN_MAX_TTL = timedelta(hours=8)


def _token_ttl(lesson: Lesson) -> timedelta:
    """Token muddati: dars tugashiga qolgan vaqt + 2 soat (ko'pi bilan 8 soat). Avval har doim 8 soat edi: dars
    tugagach ham eski token bilan xonaga qayta kirib bo'lardi (Trello 84). Kechikib boshlangan dars uchun ham kamida 2 soat."""
    planned_end = lesson.starts_at + timedelta(minutes=lesson.duration_min or 45)
    remaining = max(planned_end - timezone.now(), timedelta(0))
    return min(remaining + TOKEN_AFTER_END, TOKEN_MAX_TTL)


def issue_room_token(*, user: User, lesson_id, recording_prompt=None, request=None) -> dict:
    """Dars xonasiga kirish tokeni.

    Faqat kurs o'qituvchisi yoki yozilgan o'quvchi. O'quvchiga davomat bosiladi
    (FRD: attendance.auto_mark), o'qituvchi kirsa dars LIVE bo'ladi.
    """
    if recording_prompt is not None and not isinstance(recording_prompt, bool):
        raise ValidationError({'recording_prompt': _("true yoki false bo'lishi kerak.")})
    try:
        lesson = Lesson.objects.select_related('course').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))

    is_teacher = lesson.course.teacher_id == user.id
    is_enrolled = lesson.course.enrollments.filter(
        student=user, status=Enrollment.Status.APPROVED,
    ).exists()
    if not (is_teacher or is_enrolled):
        raise PermissionDenied(_("Bu darsga kirish huquqingiz yo'q."))
    if not is_teacher and LessonBan.objects.filter(lesson=lesson, student=user).exists():
        raise PermissionDenied(_("Siz bu darsdan chetlashtirilgansiz."))
    if lesson.status in (Lesson.Status.FINISHED, Lesson.Status.CANCELLED):
        raise ValidationError(_('Dars tugagan yoki bekor qilingan.'))
    # O'quvchi darsga FAQAT o'qituvchi boshlagandan keyin (dars LIVE bo'lgandan keyin) kira oladi — rejalashtirilgan
    # soatdan ertaroq yoki kechroq boshlangan bo'lishidan qat'i nazar (2026-11-15). O'qituvchi esa istalgan paytda
    # (hatto kuni o'tib ketgan darsni ham) kirib boshlay oladi. Boshlanmagan darsga o'quvchini kiritmaymiz: aks holda
    # hech kim o'tkazmayotgan dars uchun "kirdi" davomati yozilib qolardi. HAQIQIY himoya shu yerda (to'g'ridan-to'g'ri
    # havolada ham ishlaydi); frontend o'quvchi tugmasini ham `status == 'live'` ga qarab yoqadi.
    if not is_teacher and lesson.status != Lesson.Status.LIVE:
        raise ValidationError(_("Dars hali boshlanmagan. O'qituvchi boshlagandan keyin kira olasiz."))

    # Sanasi/vaqti kelmagan darsni o'qituvchi oldindan boshlay olmaydi (2026-12-18): aks holda dars "jonli" bo'lib jadvalda
    # va o'quvchilarda noto'g'ri ko'rinardi. Kuni o'tib ketgan darsni boshlash (kechikib) avvalgidek mumkin.
    if is_teacher and lesson.status == Lesson.Status.SCHEDULED and lesson.starts_at - timezone.now() > EARLY_START_WINDOW:
        raise ValidationError(_("Dars vaqti hali kelmagan. Darsni boshlanishiga 30 daqiqa qolganda boshlay olasiz."))

    # KRITIK XATO (2026-09-05 topilgan, ikki ishtirokchi bilan haqiqiy sinovda):
    # `can_publish_sources=[]` (bo'sh ro'yxat) LiveKit'da "cheklov YO'Q, hamma
    # manba OCHIQ" degani — "hech narsa mumkin emas" EMAS (rasmiy hujjatda
    # tasdiqlangan: https://docs.livekit.io/frontends/reference/tokens-grants/).
    # Ya'ni oldingi kod ("2026-09-04: kamera ham cheklandi" izohi bilan)
    # noto'g'ri taxminga asoslangan edi — `can_publish=True` + bo'sh
    # `can_publish_sources` kombinatsiyasi o'quvchiga darsga kirgan ZAHOTI
    # mikrofon, kamera VA ekran ulashishni TO'LIQ CHEKLOVSIZ ochib bergan,
    # grant_mic()/grant_camera()/grant_screen_share() esa amalda hech narsani
    # QO'SHIMCHA cheklamagan (cheklov boshidanoq yo'q edi). Endi o'quvchi uchun
    # `can_publish` butunlay YOPIQ boshlanadi — grant_*() funksiyalari uni
    # (aynan kerakli manba bilan birga) ANIQ ochadi.
    is_delegate = not is_teacher and lesson.host_delegate_id == user.id and lesson.status == Lesson.Status.LIVE
    student_sources = [] if is_teacher else (list(TEACHER_PUBLISH_SOURCES) if is_delegate else _open_sources(lesson, user))
    token = (
        AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(f'user-{user.id}')
        .with_name(user.get_full_name() or user.username)
        # 2026-09-05 topilgan: dars 2 soat davom etishi mumkin (yoki undan
        # biroz oshib ketishi) — token muddati AYNAN 2 soat bo'lsa, dars
        # oxiriga yaqin muddat tugab qolishi mumkin edi. LiveKit ulangan
        # klientga proaktiv yangi token yuboradi (uzilish bo'lmaydi), lekin
        # muddat tugagandan KEYIN qisqa tarmoq uzilishi + qayta ulanish bir
        # vaqtga to'g'ri kelsa — nazariy jihatdan xato berishi mumkin. Katta
        # zaxira bilan bu xavfni butunlay yo'qotamiz (hech qanday zarari yo'q).
        .with_ttl(_token_ttl(lesson))
        .with_grants(
            VideoGrants(
                room_join=True,
                room=lesson.room_name,
                room_admin=is_teacher,
                can_publish=is_teacher or bool(student_sources),
                can_subscribe=True,
                # O'qituvchi: manbalar ANIQ yozilgan (bo'sh/None "hammasi mumkin" degani, lekin mobil mijoz
                # `canPublishSources` ni o'qib mikrofon/kamera tugmalarini o'chirib qo'yardi).
                # O'quvchi: faqat "ochiq rejim" yoqilgan manbalar (bo'sh ro'yxat bilan `can_publish=False` — hech narsa ochiq emas)
                can_publish_sources=list(TEACHER_PUBLISH_SOURCES) if is_teacher else student_sources,
            )
        )
    )

    # Shartli yozuv: o'qituvchi ikki oynadan bir vaqtda kirsa ham dars bir marta boshlanadi va xabar bir marta ketadi
    started = is_teacher and lesson.status == Lesson.Status.SCHEDULED and _mark_live(lesson)
    if started:
        # Guruh chatga "jonli dars boshlandi" signali (Telegram uslubidagi
        # guruh video chat chizig'i). Xato bo'lsa ham darsga kirish to'xtamasin.
        try:
            from apps.chat import realtime as chat_realtime
            chat_realtime.broadcast_lesson_live(lesson)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger('apps').exception('lesson_live broadcast failed')
        _notify_lesson_started(lesson, user, request)
    elif is_teacher and lesson.status == Lesson.Status.LIVE:
        # 2026-09-04 tuzatildi: `live_started_at` avval FAQAT birinchi marta
        # LIVE'ga o'tganda yozilardi. O'qituvchi darsni tark etib (masalan
        # sahifani yopib), SOATLAR o'tib qaytadan kirsa — eski vaqt hamon
        # o'sha-o'sha qolganidan, auto_finish_expired_lessons darhol (yoki
        # keyingi cron aylanishida, 1-2 daqiqa ichida) uni "muddati o'tgan"
        # deb topib yopib qo'yardi — aynan qayta kirgan zahoti. Endi
        # o'qituvchi HAR safar kirganda bu vaqt yangilanadi — soat faqat
        # o'qituvchi CHINDAN uzoq vaqt (75+ daqiqa) qaytmasa ishga tushadi.
        lesson.live_started_at = timezone.now()
        lesson.save(update_fields=['live_started_at'])
    if is_teacher:
        from . import egress, recording
        if recording_prompt:  # mijoz o'qituvchidan so'raydi: tanlovgacha yozilmaydi
            recording.ask(lesson)
        if egress.enabled() and egress.wanted(lesson):  # server yozuvi: xona ochilgach Egress boshlanadi (fonda, kirish kutmaydi)
            from apps.core import background
            transaction.on_commit(lambda: background.run(egress.ensure_started_soon, lesson.id), robust=True)
    if user.role == User.Role.STUDENT:
        lesson_services.mark_joined(lesson=lesson, student=user)
        _end_screen_access(lesson.id, 'rejoined', user.id)  # yangi tokenda ekran ruxsati yo'q — eski seans osilib qolmasin
        _ensure_attention_schedule_once(lesson_id=lesson.id, student=user, lesson=lesson)

    audit.record(action='room.join', actor=user, target=lesson, request=request)
    # O'qituvchi hech qachon kutmaydi — dars boshlanishi kechikmasin.
    join_delay_ms = 0 if is_teacher else _compute_join_delay_ms()
    return {
        'token': token.to_jwt(),
        'url': settings.LIVEKIT_URL,
        'room': lesson.room_name,
        'is_teacher': is_teacher,
        'join_delay_ms': join_delay_ms,
        'open_mic': lesson.open_mic,
        'open_camera': lesson.open_camera,
        # O'quvchi ilovasi ulangan zahoti kamerani yoqsinmi (2026-12-20): ruxsat bor va ota-ona kamerani taqiqlamagan
        'camera_on_join': not is_teacher and 'camera' in student_sources,
        # Tashkilotchi (2026-12-06): `host` — boshqaruv topshirilgan o'quvchi ({id, name}) yoki null; `is_host` — siz xonani
        # boshqarasizmi. O'qituvchi qaytib kirganda `host` bo'lsa, frontend "Huquqlarni qaytarib olasizmi?" deb so'raydi.
        'host': _host_dict(lesson),
        'is_host': is_teacher or is_delegate,
        # Guruh chati dars ichida (2026-12-06): shu kursning guruh chati — frontend uni meeting ichidagi panelda ochadi (xabarlar,
        # fayl/rasm yuborish va boshqalar oddiy chat API'si va `ws/chat/<chat_room_id>/` orqali).
        'chat_room_id': _course_chat_room_id(lesson),
        # Dars yozuvi (2026-12-28), faqat o'qituvchiga: `decided=false` bo'lsa "Yozib olinsinmi?" deb so'raladi
        'recording': recording.state(lesson) if is_teacher else None,
    }


def _mark_live(lesson: Lesson) -> bool:
    """SCHEDULED -> LIVE. Qaytaradi: aynan shu so'rov boshladimi."""
    now = timezone.now()
    started = Lesson.objects.filter(pk=lesson.pk, status=Lesson.Status.SCHEDULED).update(
        status=Lesson.Status.LIVE, live_started_at=now, first_live_at=now, updated_at=now,
    )
    lesson.refresh_from_db(fields=['status', 'live_started_at', 'first_live_at'])
    if lesson.status != Lesson.Status.LIVE:  # shu orada bekor qilindi
        raise ValidationError(_('Dars tugagan yoki bekor qilingan.'))
    return bool(started)


def _course_chat_room_id(lesson: Lesson):
    try:
        from django.db import transaction

        from apps.chat.services import ensure_course_room

        with transaction.atomic():
            return str(ensure_course_room(lesson.course).id)
    except Exception:  # noqa: BLE001 — chat bo'lmasa ham darsga ulanish to'xtamasin
        logging.getLogger('apps').warning('dars %s uchun guruh chati topilmadi', lesson.id, exc_info=True)
        return None


def _notify_lesson_started(lesson: Lesson, teacher: User, request=None) -> None:
    """Dars boshlandi (o'qituvchi kirdi) — guruhning tasdiqlangan o'quvchilariga bildirishnoma + push (2026-12-05):
    "<O'qituvchi> darsga kirdi. Darsga qo'shiling!". Faqat SCHEDULED -> LIVE o'tishida (o'qituvchi qayta kirsa takrorlanmaydi);
    rejalashtirilgan soatdan oldin kirsa ham. Xato darsga kirishni to'xtatmaydi."""
    try:
        from apps.notifications.services import send_event

        students = [e.student for e in lesson.course.enrollments.filter(
            status=Enrollment.Status.APPROVED, student__is_active=True,
        ).select_related('student')]
        if not students:
            return
        name = teacher.get_full_name() or teacher.username
        title = lesson.title or lesson.course.title
        send_event(
            sender=teacher, recipients=students, kind='lesson.started',
            description=lambda: _("{name} darsga kirdi. «{title}» darsiga qo'shiling!").format(name=name, title=title),
            data={'lesson_id': str(lesson.id), 'course_id': str(lesson.course_id), 'teacher_id': str(teacher.id)},
            link_type='lesson', link_id=str(lesson.id), request=request,
        )
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').exception('lesson started notification failed (%s)', lesson.id)


def leave_room(*, user: User, lesson_id, request=None) -> bool:
    updated = lesson_services.mark_left(lesson_id=lesson_id, student=user)
    if updated:
        audit.record(action='room.leave', actor=user, meta={'lesson_id': str(lesson_id)}, request=request)
    if _is_uuid(lesson_id):
        _end_screen_access(lesson_id, 'left', user.id)
    return updated


def _end_screen_access(lesson_id, reason: str, user_id=None) -> None:
    from . import screen_access

    screen_access.end_for(lesson_id=lesson_id, reason=reason, user_id=user_id)


# ── "Siz shu yerdamisiz?" — diqqat tekshiruvi ──────────────────────────────

def _attention_offsets(lesson: Lesson, real_start) -> list[int]:
    """Darsning HAQIQIY boshlanishidan hisoblangan tekshiruv sekundlari (soni va vaqti).

    2026-11-10: avval har o'quvchiga o'z kirgan vaqtidan boshlab 3-5 ta TASODIFIY
    vaqt tanlanardi (`random.sample`) — ular dars boshida/oxirida to'planib
    qolishi, kech kirgan o'quvchida esa dars oxirigacha siqilib chiqishi mumkin
    edi. Endi dars teng `count` ta bo'lakka bo'linadi va har bo'lakda BITTA
    tasodifiy vaqt tanlanadi (bo'lak chetlaridan padding bilan) — shunda
    tekshiruvlar butun dars bo'ylab teng yoyiladi va hech qachon ketma-ket
    kelmaydi. Soni darsning uzunligiga qarab: har ~24 daqiqaga bitta
    (2 soatlik dars = 5 ta), kamida 3, ko'pi bilan 8.

    Jadval darsning o'zi uchun BIR XIL (barcha o'quvchiga) — lekin server
    siri (SECRET_KEY) bilan aralashtirilgan urug'dan chiqadi, shuning uchun
    o'quvchi uni oldindan bila olmaydi.
    """
    total = lesson.duration_min * 60
    count = max(ATTENTION_MIN_COUNT, min(ATTENTION_MAX_COUNT, round(lesson.duration_min / ATTENTION_EVERY_MIN)))
    usable_start = ATTENTION_EDGE_SEC
    span = total - 2 * ATTENTION_EDGE_SEC  # dars boshi va oxirida bo'sh chekka qoladi
    if span <= 0:
        return []
    segment = span / count
    pad = segment * ATTENTION_SEGMENT_PAD
    rng = random.Random(f'{settings.SECRET_KEY}:{lesson.id}:{int(real_start.timestamp())}')
    return [int(usable_start + i * segment + rng.uniform(pad, segment - pad)) for i in range(count)]


def _ensure_attention_schedule(*, lesson: Lesson, student: User) -> bool:
    """O'quvchi uchun tekshiruvlarni yaratadi. Jadval tayyor (yoki endi yaratildi)
    bo'lsa True, dars hali LIVE emas bo'lsa False qaytaradi.

    DIQQAT: dars LIVE bo'lmaguncha jadval QO'YILMAYDI. Aks holda o'quvchi
    o'qituvchidan oldin kirsa, vaqtlar rejalashtirilgan soatdan hisoblanib,
    o'qituvchi kech boshlaganda noto'g'ri vaqtlarda chiqardi. Kech kirgan
    o'quvchiga o'tib ketgan vaqtlar qo'yilmaydi (o'sha paytda u darsda yo'q edi)
    — faqat qolgan tekshiruvlar keladi, ular siqilib chiqmaydi."""
    if lesson.status != Lesson.Status.LIVE or not lesson.live_started_at:
        return False
    if AttentionCheck.objects.filter(lesson=lesson, student=student).exists():
        return True
    real_start = lesson.began_at  # HAQIQIY boshlanish (o'qituvchi kech/erta boshlashi mumkin)
    earliest = timezone.now() + timedelta(minutes=1)  # kirgan zahoti popup chiqmasin
    due = [real_start + timedelta(seconds=o) for o in _attention_offsets(lesson, real_start)]
    AttentionCheck.objects.bulk_create([
        AttentionCheck(lesson=lesson, student=student, due_at=when) for when in due if when >= earliest
    ])
    return True


def _ensure_attention_schedule_once(*, lesson_id, student: User, lesson: Lesson | None = None):
    """Polling (har 3s) har safar bazaga bormasligi uchun: jadval tayyor bo'lgach
    kesh belgisi qo'yiladi; parallel so'rovlar ikki marta yaratmasin deb qisqa qulf."""
    done_key = f'attn:done:{lesson_id}:{student.id}'
    if cache.get(done_key):
        return
    lock_key = f'attn:lock:{lesson_id}:{student.id}'
    if not cache.add(lock_key, 1, 10):
        return
    try:
        if lesson is None:
            lesson = Lesson.objects.select_related('course').filter(pk=lesson_id).first()
            if lesson is None or not lesson.course.enrollments.filter(
                student=student, status=Enrollment.Status.APPROVED,
            ).exists():
                return
        if _ensure_attention_schedule(lesson=lesson, student=student):
            cache.set(done_key, 1, 8 * 3600)
    finally:
        # Qulf faqat bajarilayotgan paytda kerak. Dars hali LIVE bo'lmasa ham
        # darhol bo'shatiladi, aks holda o'qituvchi boshlagach keyingi polling
        # 10s bloklanib qolardi.
        cache.delete(lock_key)


ATTENTION_REPUSH_SEC = 6  # javob bo'lmasa, oyna ochilgandan shuncha soniya keyin YANA BIR marta yuboriladi (xabar yo'qolsa)


def push_due_attention(*, now=None) -> int:
    """Vaqti kelgan (oyna ichidagi, javobsiz) tekshiruvlarni shu o'quvchining doska socketiga yuboradi (har tekshiruvga ko'pi bilan 2 marta).
    Mijoz endi har 3-6 soniyada so'ramaydi — bu eng katta yukni (1000 o'quvchida ~167 so'rov/s) olib tashlaydi. Socket uzilgan o'quvchi
    sekinroq polling bilan baribir ko'radi. Cache ishlamasa — jim o'tadi (polling zaxirasi bor). Qaytaradi: yuborilgan hodisalar soni."""
    from apps.board import realtime as board_realtime

    now = now or timezone.now()
    rows = AttentionCheck.objects.filter(
        answered_at__isnull=True, lesson__status=Lesson.Status.LIVE,
        due_at__lte=now, due_at__gt=now - timedelta(seconds=ATTENTION_WINDOW_SEC),
    ).values_list('id', 'lesson_id', 'student_id', 'due_at')
    pushed = 0
    for check_id, lesson_id, student_id, due_at in rows:
        try:
            first = cache.add(f'attn:push1:{check_id}', 1, 120)
            again = (not first) and (now - due_at).total_seconds() >= ATTENTION_REPUSH_SEC and cache.add(f'attn:push2:{check_id}', 1, 120)
        except Exception:  # noqa: BLE001
            continue
        if first or again:
            try:
                board_realtime.broadcast_attention(lesson_id, student_id, check_id, due_at)
                pushed += 1
            except Exception:  # noqa: BLE001 — socket qatlami xatosi cron'ni yiqitmasin
                import logging
                logging.getLogger('apps').exception('attention push failed')
    return pushed


def pending_attention(*, user: User, lesson_id) -> AttentionCheck | None:
    """Hozir ko'rsatilishi kerak bo'lgan tekshiruv (15s oynasi ichida, javobsiz)."""
    # O'quvchi dars LIVE bo'lmasdan kirgan bo'lsa, jadval shu yerda (polling orqali) yaratiladi.
    if user.role == User.Role.STUDENT and lesson_id:
        try:
            _ensure_attention_schedule_once(lesson_id=lesson_id, student=user)
        except (ValueError, TypeError, DjangoValidationError):  # noto'g'ri lesson_id
            return None
    now = timezone.now()
    return AttentionCheck.objects.filter(
        lesson_id=lesson_id, student=user, answered_at__isnull=True,
        due_at__lte=now, due_at__gt=now - timedelta(seconds=ATTENTION_WINDOW_SEC),
    ).first()


def answer_attention(*, user: User, check_id) -> AttentionCheck:
    try:
        check = AttentionCheck.objects.get(pk=check_id, student=user)
    except (AttentionCheck.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Tekshiruv topilmadi.'))
    now = timezone.now()
    deadline = check.due_at + timedelta(seconds=ATTENTION_WINDOW_SEC + ATTENTION_GRACE_SEC)
    if check.answered_at is not None:
        return check
    if now > deadline:
        raise ValidationError(_('Vaqt tugadi — bu tekshiruv o\'tkazib yuborilgan.'))
    check.answered_at = now
    check.save(update_fields=['answered_at'])
    return check


# ── Anti-cheat: fokus jurnali ──────────────────────────────────────────────

def _notify_focus_parents(lesson: Lesson, student: User, parents: list, exit_count: int) -> None:
    """Chegarasi to'lgan kuzatuvchilarga `focus.alert` bildirishnomasi — har biriga bitta dars uchun bir marta. `analytics` roziligi
    o'chiq bo'lsa yuborilmaydi (davomat xabarlari bilan bir xil qoida). Xato o'quvchining so'rovini to'xtatmaydi."""
    from apps.accounts import consent
    from apps.accounts.services import _display_name
    from apps.notifications.services import send_event

    try:
        if not parents or consent.is_denied(student, 'analytics'):
            return
        with transaction.atomic():
            alert = FocusAlert.objects.select_for_update().get(lesson=lesson, student=student)
            due = [p for p in parents if str(p.pk) not in alert.notified_parents]
            if not due:
                return
            alert.notified_parents = [*alert.notified_parents, *(str(p.pk) for p in due)]
            alert.save(update_fields=['notified_parents', 'updated_at'])
            name = _display_name(student)
            send_event(
                sender=student, recipients=due, kind='focus.alert', link_type='lesson', link_id=str(lesson.pk),
                description=lambda: _('%(name)s darsdan %(count)s marta chiqib ketdi · %(course)s') % {'name': name, 'count': exit_count, 'course': lesson.course.title},
                data={'student_id': str(student.pk), 'lesson_id': str(lesson.pk), 'course_id': str(lesson.course_id),
                      'course_title': lesson.course.title, 'name': name, 'exit_count': exit_count},
            )
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').exception('focus.alert bildirishnomasi yuborilmadi')


def record_focus(*, user: User, lesson_id, kind: str) -> dict:
    """Chiqib-kirishni yozadi. 'exit' bo'lsa shu darsdagi jami chiqishlar soni va
    ogohlantirish darajasini qaytaradi: threshold'gacha — o'quvchining o'ziga
    ogohlantirish, threshold'da (bir marta) — ota-onaga FocusAlert yaratiladi.
    """
    if kind not in FocusEvent.Kind.values:
        raise ValidationError({'kind': _('exit yoki return.')})
    try:
        lesson = Lesson.objects.select_related('course').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    _require_enrolled(user, lesson)
    if lesson.status != Lesson.Status.LIVE:  # dars tugagach sahifani yopish "darsdan chiqib ketdi" emas
        return {'kind': kind, 'exit_count': None, 'threshold': None, 'parent_notified': False}
    event = FocusEvent.objects.create(lesson=lesson, student=user, kind=kind)

    # O'qituvchiga darhol ko'rinishi kerak (burchakda "diqqat qilmayapti"
    # belgisi) — doska WebSocket kanali orqali (dars davomida hamma shunga
    # ulangan, yangi ulanish ochish shart emas). Xato broadcast qilmasin.
    try:
        from apps.board import realtime as board_realtime
        board_realtime.broadcast_focus(
            lesson_id, student_id=str(user.id),
            name=user.first_name or user.username, kind=kind,
        )
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('focus broadcast failed')

    if kind != FocusEvent.Kind.EXIT:
        return {'kind': kind, 'exit_count': None, 'threshold': None, 'parent_notified': False}

    exit_count = FocusEvent.objects.filter(
        lesson=lesson, student=user, kind=FocusEvent.Kind.EXIT,
    ).count()
    # Har kuzatuvchi o'z chegarasini tanlaydi (2026-12-20); o'quvchiga eng kichigi ko'rsatiladi
    links = list(ParentChildLink.objects.filter(
        student=user, status=ParentChildLink.Status.APPROVED, parent__is_active=True).select_related('parent'))
    threshold = min((link.focus_alert_after for link in links), default=settings.FOCUS_PARENT_ALERT_THRESHOLD)
    parent_notified = exit_count >= threshold
    if parent_notified:
        # Faqat birinchi chegaradan oshgan safar yaratiladi — spam bo'lmasin
        FocusAlert.objects.get_or_create(
            lesson=lesson, student=user, defaults={'exit_count': exit_count},
        )
        _notify_focus_parents(lesson, user, [link.parent for link in links if exit_count >= link.focus_alert_after], exit_count)
    return {
        'kind': event.kind, 'exit_count': exit_count,
        'threshold': threshold, 'parent_notified': parent_notified,
    }


def away_students(lesson: Lesson) -> list[dict]:
    """Hozir darsdan "chiqib ketgan" (oynadan chiqib, hali qaytmagan)
    o'quvchilar — o'qituvchi doskani (qayta) ochganda darhol ko'rishi uchun
    (WebSocket ulanishidan oldingi holatni ham qamrab oladi)."""
    # Faqat "o'zidan keyin hodisa yo'q chiqish" — ya'ni o'quvchining OXIRGI hodisasi chiqish bo'lganlar. Bazada filtrlanadi:
    # javobda faqat hozir chiqib turganlar (bir necha o'quvchi), butun jurnal (minglab qator) emas.
    later = FocusEvent.objects.filter(
        lesson=lesson, student=OuterRef('student'), created_at__gt=OuterRef('created_at'),
    )
    rows = (
        FocusEvent.objects.filter(lesson=lesson, kind=FocusEvent.Kind.EXIT)
        .annotate(has_later=Exists(later)).filter(has_later=False)
        .select_related('student').order_by('created_at')
    )
    names = {e.student_id: e.student.first_name or e.student.username for e in rows}
    return [{'student_id': str(sid), 'name': name} for sid, name in names.items()]


def _require_enrolled(user: User, lesson: Lesson) -> None:
    if not lesson.course.enrollments.filter(student=user, status=Enrollment.Status.APPROVED).exists():
        raise PermissionDenied(_("Bu darsga kirish huquqingiz yo'q."))


def _require_in_live_lesson(user: User, lesson: Lesson) -> None:
    """Mikrofon/kamera so'rovi: guruh o'quvchisi, chetlatilmagan, dars jonli."""
    _require_enrolled(user, lesson)
    if LessonBan.objects.filter(lesson=lesson, student=user).exists():
        raise PermissionDenied(_("Siz bu darsdan chetlashtirilgansiz."))
    if lesson.status != Lesson.Status.LIVE:
        raise ValidationError({'detail': _('Dars jonli emas.')})


def _grant_in_room(update, what: str) -> None:
    """Ishtirokchiga ruxsat qo'shadi. U xonada bo'lmasa (yoki LiveKit javob bermasa) 500 emas, tushunarli 400."""
    try:
        asyncio.run(update())
    except Exception as exc:  # noqa: BLE001
        logging.getLogger('apps').warning('%s LiveKit xatosi: %s', what, exc)
        raise ValidationError({'detail': _("O'quvchi hozir dars xonasida emas yoki jonli dars serveri javob bermadi.")}) from None


def request_mic(*, user: User, lesson_id, request=None) -> None:
    """O'quvchi mikrofon so'raydi ("qo'l ko'tarish").

    Bazaga ham yoziladi (MicRequest, idempotent — qayta so'rasa dublikat
    yaratilmaydi), NA FAQAT WebSocket orqali yuboriladi — shu sabab
    o'qituvchi so'rovdan keyin kirsa yoki sahifani yangilasa ham,
    `pending_mic_requests()` orqali joriy holat qayta tiklanadi.
    """
    try:
        lesson = Lesson.objects.select_related('course').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    _require_in_live_lesson(user, lesson)

    from apps.lessons.models import MicRequest
    MicRequest.objects.get_or_create(lesson=lesson, student=user)

    try:
        from apps.board import realtime as board_realtime
        board_realtime.broadcast_mic_request(
            lesson_id, student_id=str(user.id),
            name=user.first_name or user.username,
        )
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('mic_request broadcast failed')

    audit.record(action='room.mic_request', actor=user, target=lesson, request=request)


def pending_mic_requests(lesson: Lesson) -> list[dict]:
    """Hozir javob kutilayotgan mikrofon so'rovlari — o'qituvchi doskani
    (qayta) ochganda darhol ko'rishi uchun (WebSocket ulanishidan oldingi
    yoki undan keyingi holatni ham qamrab oladi)."""
    from apps.lessons.models import MicRequest

    requests = MicRequest.objects.filter(lesson=lesson).select_related('student')
    return [
        {'student_id': str(r.student_id), 'name': r.student.first_name or r.student.username}
        for r in requests
    ]


# ── Kamera ruxsati (2026-09-04: mikrofon bilan bir xil naqsh — avval erkin edi) ──

def _cancel_media_request(*, kind: str, user: User, lesson_id, request=None) -> bool:
    """O'quvchi o'zining kutayotgan mikrofon/kamera so'rovini bekor qiladi (idempotent). Qaytaradi: bekor qilingan-qilinmagani."""
    from apps.board import realtime as board_realtime
    from apps.lessons.models import CameraRequest, MicRequest

    model, broadcast = (
        (MicRequest, board_realtime.broadcast_mic_request_cancelled) if kind == 'mic'
        else (CameraRequest, board_realtime.broadcast_camera_request_cancelled)
    )
    if not _is_uuid(lesson_id):
        raise NotFound(_('Dars topilmadi.'))
    deleted, _details = model.objects.filter(lesson_id=lesson_id, student=user).delete()
    if deleted:
        try:
            broadcast(lesson_id, student_id=str(user.id))
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger('apps').exception('%s request cancel broadcast failed', kind)
        audit.record(action=f'room.{kind}_request_cancel', actor=user, request=request)
    return bool(deleted)


def cancel_mic_request(*, user: User, lesson_id, request=None) -> bool:
    return _cancel_media_request(kind='mic', user=user, lesson_id=lesson_id, request=request)


def cancel_camera_request(*, user: User, lesson_id, request=None) -> bool:
    return _cancel_media_request(kind='camera', user=user, lesson_id=lesson_id, request=request)


def request_camera(*, user: User, lesson_id, request=None) -> None:
    """O'quvchi kamera so'raydi. `request_mic` bilan bir xil naqsh."""
    try:
        lesson = Lesson.objects.select_related('course').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    _require_in_live_lesson(user, lesson)
    from apps.accounts import consent

    consent.require(user, 'camera')  # ota-ona kamerani o'chirgan bo'lsa so'rov ham yuborib bo'lmaydi (403 consent_required)

    from apps.lessons.models import CameraRequest
    CameraRequest.objects.get_or_create(lesson=lesson, student=user)

    try:
        from apps.board import realtime as board_realtime
        board_realtime.broadcast_camera_request(
            lesson_id, student_id=str(user.id),
            name=user.first_name or user.username,
        )
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('camera_request broadcast failed')

    audit.record(action='room.camera_request', actor=user, target=lesson, request=request)


def pending_camera_requests(lesson: Lesson) -> list[dict]:
    from apps.lessons.models import CameraRequest

    requests = CameraRequest.objects.filter(lesson=lesson).select_related('student')
    return [
        {'student_id': str(r.student_id), 'name': r.student.first_name or r.student.username}
        for r in requests
    ]


def grant_camera(*, teacher: User, lesson_id, student_id, request=None) -> bool:
    """O'qituvchi o'quvchiga kamera ruxsatini jonli ochadi — `grant_mic` bilan
    bir xil naqsh, mavjud ruxsatlarni (mikrofon/ekran) saqlab qolib qo'shadi."""
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    try:
        student = User.objects.get(pk=student_id, role=User.Role.STUDENT)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'quvchi topilmadi."))

    from apps.accounts import consent

    consent.require(student, 'camera')  # o'qituvchi ham ota-ona taqiqlagan kamerani ochib bera olmaydi

    identity = f'user-{student.id}'

    async def _update():
        from livekit.protocol.room import RoomParticipantIdentity

        client = LiveKitAPI(
            url=_livekit_http_url(),
            api_key=settings.LIVEKIT_API_KEY,
            api_secret=settings.LIVEKIT_API_SECRET,
        )
        try:
            info = await client.room.get_participant(RoomParticipantIdentity(
                room=lesson.room_name, identity=identity,
            ))
            sources = set(info.permission.can_publish_sources) | {TrackSource.CAMERA}
            await client.room.update_participant(UpdateParticipantRequest(
                room=lesson.room_name,
                identity=identity,
                permission=ParticipantPermission(
                    can_subscribe=True,
                    can_publish=True,
                    can_publish_data=True,
                    can_publish_sources=list(sources),
                ),
            ))
        finally:
            await client.aclose()

    _grant_in_room(_update, 'grant_camera')

    from apps.lessons.models import CameraRequest
    CameraRequest.objects.filter(lesson=lesson, student=student).delete()

    try:
        from apps.board import realtime as board_realtime
        board_realtime.broadcast_camera_granted(lesson_id, student_id=str(student.id))
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('camera_granted broadcast failed')

    audit.record(
        action='room.grant_camera', actor=teacher, target=lesson,
        meta={'student_id': str(student.id)}, request=request,
    )
    return True


def deny_camera(*, teacher: User, lesson_id, student_id, request=None) -> bool:
    """O'qituvchi kamera so'rovini rad etadi — `deny_mic` bilan bir xil naqsh."""
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    try:
        student = User.objects.get(pk=student_id, role=User.Role.STUDENT)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'quvchi topilmadi."))

    from apps.lessons.models import CameraRequest
    deleted, _per_model = CameraRequest.objects.filter(lesson=lesson, student=student).delete()

    if deleted:
        try:
            from apps.board import realtime as board_realtime
            board_realtime.broadcast_camera_denied(lesson_id, student_id=str(student.id))
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger('apps').exception('camera_denied broadcast failed')

        audit.record(
            action='room.deny_camera', actor=teacher, target=lesson,
            meta={'student_id': str(student.id)}, request=request,
        )
    return bool(deleted)


# ── Ekran share ruxsati (o'qituvchi beradi) ────────────────────────────────

def _livekit_http_url() -> str:
    """Server-server API chaqiriqlari uchun LiveKit manzili.

    LIVEKIT_API_URL berilgan bo'lsa — o'sha (prod: docker tarmog'i ichidan
    http://livekit:7880 — Caddy/TLS orqali aylanib yurmaydi). Bo'lmasa
    LIVEKIT_URL'dan hosil qilinadi (dev).
    """
    api_url = getattr(settings, 'LIVEKIT_API_URL', '')
    if api_url:
        return api_url
    return settings.LIVEKIT_URL.replace('wss://', 'https://').replace('ws://', 'http://')


def grant_screen_share(*, teacher: User, lesson_id, identity: str, request=None) -> bool:
    """O'qituvchi o'quvchiga ekran ulashish ruxsatini jonli ochadi (LiveKit server
    API) — `grant_mic`/`grant_camera` bilan bir xil naqsh: mavjud ruxsatlarni
    (mikrofon/kamera) saqlab qolib, ustiga faqat ekran ulashishni qo'shadi.

    XATO EDI (2026-09-05 topilgan, ikki ishtirokchi bilan haqiqiy sinovda):
    avval bu funksiya butun ro'yxatni [CAMERA, MICROPHONE, SCREEN_SHARE,
    SCREEN_SHARE_AUDIO] bilan QATTIQ ALMASHTIRARDI — ya'ni o'qituvchi FAQAT
    ekran ulashishga ruxsat bermoqchi bo'lsa ham, o'quvchiga BEXOSDAN kamera
    va mikrofonni HAM ochib yuborardi (yoki oldin faqat mikrofon berilgan
    bo'lsa, uni ekran ulashish ruxsati BILAN ALMASHTIRIB, mikrofonni yo'qotib
    qo'yardi — chunki `update_participant` ro'yxatni to'liq ALMASHTIRADI,
    qo'shmaydi)."""
    try:
        lesson = Lesson.objects.select_related('course').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    if not is_room_host(teacher, lesson):
        raise PermissionDenied(_("Faqat kurs o'qituvchisi ruxsat beradi."))

    async def _update():
        from livekit.protocol.room import RoomParticipantIdentity

        client = LiveKitAPI(
            url=_livekit_http_url(),
            api_key=settings.LIVEKIT_API_KEY,
            api_secret=settings.LIVEKIT_API_SECRET,
        )
        try:
            info = await client.room.get_participant(RoomParticipantIdentity(
                room=lesson.room_name, identity=identity,
            ))
            sources = set(info.permission.can_publish_sources) | {
                TrackSource.SCREEN_SHARE, TrackSource.SCREEN_SHARE_AUDIO,
            }
            await client.room.update_participant(UpdateParticipantRequest(
                room=lesson.room_name,
                identity=identity,
                permission=ParticipantPermission(
                    can_subscribe=True,
                    can_publish=True,
                    can_publish_data=True,
                    can_publish_sources=list(sources),
                ),
            ))
        finally:
            await client.aclose()

    _grant_in_room(_update, 'grant_screen_share')
    audit.record(
        action='room.allow_share', actor=teacher, target=lesson,
        meta={'identity': identity}, request=request,
    )
    return True


def grant_screen_share_quietly(*, lesson: Lesson, student_id, request=None) -> bool:
    """O'quvchi ekran so'roviga rozi bo'lganda ruxsat (`screen_access`). Xonada bo'lmasa yoki LiveKit javob bermasa `False`."""
    try:
        return grant_screen_share(
            teacher=lesson.course.teacher, lesson_id=lesson.id, identity=f'user-{student_id}', request=request)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger('apps').warning('screen_access LiveKit xatosi: %s', exc)
        return False


def grant_mic(*, teacher: User, lesson_id, student_id, request=None) -> bool:
    """O'qituvchi o'quvchiga mikrofon ruxsatini jonli ochadi (LiveKit server
    API) — (agar oldin berilgan bo'lsa) kamera/ekran ulashish ruxsatini
    saqlab qolib, ustiga mikrofonni qo'shadi."""
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    try:
        student = User.objects.get(pk=student_id, role=User.Role.STUDENT)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'quvchi topilmadi."))

    identity = f'user-{student.id}'

    async def _update():
        from livekit.protocol.room import RoomParticipantIdentity

        client = LiveKitAPI(
            url=_livekit_http_url(),
            api_key=settings.LIVEKIT_API_KEY,
            api_secret=settings.LIVEKIT_API_SECRET,
        )
        try:
            # Joriy ruxsatlarni o'qib, ustiga mikrofonni QO'SHAMIZ — agar
            # oldin ekran ulashish berilgan bo'lsa, uni tasodifan olib
            # tashlab qo'ymaslik uchun (update_participant butun ro'yxatni
            # ALMASHTIRADI, qo'shmaydi).
            info = await client.room.get_participant(RoomParticipantIdentity(
                room=lesson.room_name, identity=identity,
            ))
            sources = set(info.permission.can_publish_sources) | {TrackSource.MICROPHONE}
            await client.room.update_participant(UpdateParticipantRequest(
                room=lesson.room_name,
                identity=identity,
                permission=ParticipantPermission(
                    can_subscribe=True,
                    can_publish=True,
                    can_publish_data=True,
                    can_publish_sources=list(sources),
                ),
            ))
        finally:
            await client.aclose()

    _grant_in_room(_update, 'grant_mic')

    from apps.lessons.models import MicRequest
    MicRequest.objects.filter(lesson=lesson, student=student).delete()

    try:
        from apps.board import realtime as board_realtime
        board_realtime.broadcast_mic_granted(lesson_id, student_id=str(student.id))
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('mic_granted broadcast failed')

    audit.record(
        action='room.grant_mic', actor=teacher, target=lesson,
        meta={'student_id': str(student.id)}, request=request,
    )
    return True


def deny_mic(*, teacher: User, lesson_id, student_id, request=None) -> bool:
    """O'qituvchi mikrofon so'rovini rad etadi — LiveKit ruxsati BERILMAYDI,
    faqat navbatdagi so'rov o'chiriladi. So'rov hal bo'lgani uchun (o'chirilgani
    uchun) o'quvchi keyin yana so'ray oladi."""
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    try:
        student = User.objects.get(pk=student_id, role=User.Role.STUDENT)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'quvchi topilmadi."))

    from apps.lessons.models import MicRequest
    deleted, _per_model = MicRequest.objects.filter(lesson=lesson, student=student).delete()

    if deleted:
        try:
            from apps.board import realtime as board_realtime
            board_realtime.broadcast_mic_denied(lesson_id, student_id=str(student.id))
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger('apps').exception('mic_denied broadcast failed')

        audit.record(
            action='room.deny_mic', actor=teacher, target=lesson,
            meta={'student_id': str(student.id)}, request=request,
        )
    return bool(deleted)


# ── Taklif va chetlashtirish (Zoom uslubidagi invite/ban) ──────────────────

# ── Mikrofon/kamera ruxsatini olish va ochiq rejim (2026-11-10) ─────────────────────────────────

_MEDIA = {
    'audio': {'source': TrackSource.MICROPHONE, 'sources': (TrackSource.MICROPHONE,), 'event': 'mic_revoked', 'label': 'mikrofon'},
    'video': {'source': TrackSource.CAMERA, 'sources': (TrackSource.CAMERA,), 'event': 'camera_revoked', 'label': 'kamera'},
    # Ekran ulashish ruxsati ham bir martalik (2026-11-12): o'quvchi ulashishni to'xtatgach `release-media` bilan olinadi
    'screen': {
        'source': TrackSource.SCREEN_SHARE, 'sources': (TrackSource.SCREEN_SHARE, TrackSource.SCREEN_SHARE_AUDIO),
        'event': 'screen_revoked', 'label': 'ekran',
    },
}
_KIND_ALIASES = {
    'audio': 'audio', 'mic': 'audio', 'microphone': 'audio', 'video': 'video', 'camera': 'video',
    'screen': 'screen', 'screen_share': 'screen', 'screenshare': 'screen',
}


def _media_kind(value) -> str:
    kind = _KIND_ALIASES.get(str(value or 'audio').lower())
    if kind is None:
        raise ValidationError({'kind': _("audio (microphone), video (camera) yoki screen (screen_share) bo'lishi kerak.")})
    return kind


def _open_sources(lesson: Lesson, user: User) -> list:
    """Ochiq rejim yoqilgan manbalar (o'quvchi tokeni uchun). Kamerada ota-ona roziligi baribir hisobga olinadi."""
    from apps.accounts import consent

    sources = []
    if lesson.open_mic:
        sources.append('microphone')
    if lesson.open_camera and not consent.is_denied(user, 'camera'):
        sources.append('camera')
    return sources


def _broadcast(lesson_id, name: str, *args) -> None:
    try:
        from apps.board import realtime as board_realtime
        getattr(board_realtime, name)(lesson_id, *args)
    except Exception:  # noqa: BLE001 — realtime xatosi asosiy amalni buzmasin
        import logging
        logging.getLogger('apps').exception('%s broadcast failed', name)


def _student_id(identity: str):
    return identity[5:] if identity.startswith('user-') else identity


def _people(listing) -> list:
    """Xonadagi odamlar. Server yozuvchisi (Egress, `EG_...`) tashlanadi: unga ruxsat yozilsa LiveKit "yashirin" belgisini
    o'chiradi va u ishtirokchilar ro'yxatida o'quvchidek ko'rinadi."""
    return [p for p in listing.participants if p.identity.startswith('user-')]


async def _revoke_media(room_name: str, kind: str, skip: set, only=None, mute: bool = True) -> list:
    """Xonadagi ishtirokchilardan (o'qituvchi/`skip` dan tashqari, `only` berilsa faqat shular) shu manbani O'CHIRADI (mute) va
    RUXSATini qaytarib oladi. Qaytaradi: tegilgan ishtirokchilar identity'lari. Ruxsat ro'yxati bo'shab qolsa `can_publish=False`
    (bo'sh ro'yxat LiveKit'da "hammasi ochiq" degani — shuning uchun ochiq qoldirmaymiz)."""
    from livekit.protocol.models import TrackType
    from livekit.protocol.room import ListParticipantsRequest, MuteRoomTrackRequest

    spec = _MEDIA[kind]
    track_type = TrackType.AUDIO if kind == 'audio' else TrackType.VIDEO
    if kind == 'screen':
        mute = False  # ekran ulashish ruxsati faqat `release_media` orqali olinadi (o'quvchi o'zi to'xtatgach)
    client = LiveKitAPI(url=_livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET)
    touched = []
    try:
        listing = await client.room.list_participants(ListParticipantsRequest(room=room_name))
        for participant in _people(listing):
            if participant.identity in skip or (only is not None and participant.identity not in only):
                continue
            changed = False
            if mute:
                for track in participant.tracks:
                    # video: faqat kamera (ekran ulashish emas); audio: barcha ovoz treklari
                    if track.type != track_type or track.muted:
                        continue
                    if kind == 'video' and getattr(track, 'source', TrackSource.CAMERA) != TrackSource.CAMERA:
                        continue
                    await client.room.mute_published_track(MuteRoomTrackRequest(
                        room=room_name, identity=participant.identity, track_sid=track.sid, muted=True,
                    ))
                    changed = True
            permission = getattr(participant, 'permission', None)
            if permission is not None and set(spec['sources']) & set(permission.can_publish_sources):
                sources = set(permission.can_publish_sources) - set(spec['sources'])
                await client.room.update_participant(UpdateParticipantRequest(
                    room=room_name, identity=participant.identity,
                    permission=ParticipantPermission(
                        can_subscribe=True, can_publish=bool(sources), can_publish_data=True, can_publish_sources=list(sources),
                    ),
                ))
                changed = True
            if changed:
                touched.append(participant.identity)
    finally:
        await client.aclose()
    return touched


async def _open_media(room_name: str, kind: str, skip: set, denied: set) -> list:
    """Xonadagi barcha o'quvchilarga shu manbani yoqish RUXSATINI qo'shadi (mavjud ruxsatlar saqlanadi). `denied` — ota-ona
    roziligi yo'q o'quvchilar identity'lari (kamera uchun)."""
    from livekit.protocol.room import ListParticipantsRequest

    source = _MEDIA[kind]['source']
    client = LiveKitAPI(url=_livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET)
    touched = []
    try:
        listing = await client.room.list_participants(ListParticipantsRequest(room=room_name))
        for participant in _people(listing):
            if participant.identity in skip or participant.identity in denied:
                continue
            sources = set(participant.permission.can_publish_sources) | {source}
            await client.room.update_participant(UpdateParticipantRequest(
                room=room_name, identity=participant.identity,
                permission=ParticipantPermission(
                    can_subscribe=True, can_publish=True, can_publish_data=True, can_publish_sources=list(sources),
                ),
            ))
            touched.append(participant.identity)
    finally:
        await client.aclose()
    return touched


def _run_livekit(coro_factory, lesson: Lesson, what: str):
    """LiveKit chaqiruvi: xato bo'lsa dars jonli emasligida bo'sh natija, jonli bo'lsa 400 (mijozga tafsilotsiz)."""
    try:
        return asyncio.run(coro_factory())
    except Exception as exc:  # noqa: BLE001 — LiveKit xatosi (xona yo'q, server javob bermadi)
        import logging

        logging.getLogger('apps').warning('%s LiveKit xatosi: %s', what, exc)
        if lesson.status != Lesson.Status.LIVE:
            return []  # dars jonli emas — tegiladigan hech kim yo'q
        raise ValidationError({'detail': _("Jonli dars serveriga ulanib bo'lmadi. Birozdan keyin urinib ko'ring.")}) from None


def restrict_media(*, teacher: User, lesson_id, kind='audio', except_ids=None, only_ids=None, request=None) -> int:
    """O'qituvchi hamma o'quvchining mikrofonini (`kind=audio`) yoki kamerasini (`kind=video`) o'chiradi VA ruxsatini qaytarib oladi
    (2026-11-10): `can_publish_sources` dan manba olib tashlanadi; o'qituvchi va `except_ids` ga tegilmaydi. Qayta yoqish uchun
    o'quvchi yana so'rov yuboradi (yoki "ochiq" rejim yoqiladi). Har o'quvchiga `mic_revoked`/`camera_revoked` hodisasi boradi.
    `only_ids` berilsa — faqat shu ishtirokchilar (bitta o'quvchini o'chirish, `mute_one`).
    Qaytaradi: tegilgan ishtirokchilar soni."""
    kind = _media_kind(kind)
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    skip = {f'user-{teacher.id}', f'user-{lesson.course.teacher_id}'} | {f'user-{i}' for i in (except_ids or [])}
    if lesson.host_delegate_id:
        skip.add(f'user-{lesson.host_delegate_id}')
    only = {f'user-{i}' for i in only_ids} if only_ids is not None else None
    touched = _run_livekit(lambda: _revoke_media(lesson.room_name, kind, skip, only=only), lesson, f'restrict_media({kind})')
    for identity in touched:
        _broadcast(lesson.id, f"broadcast_{_MEDIA[kind]['event']}", _student_id(identity))
    if only is not None:
        action = 'room.mute' if kind == 'audio' else 'room.camera_off'
    else:
        action = 'room.mute_all' if kind == 'audio' else 'room.camera_off_all'
    audit.record(action=action, actor=teacher, target=lesson, meta={'count': len(touched), 'only': sorted(only_ids or [])}, request=request)
    return len(touched)


def mute_one(*, teacher: User, lesson_id, student_id, kind='audio', request=None) -> bool:
    """Bitta o'quvchining mikrofonini (yoki kamerasini) o'chiradi va ruxsatini oladi — `mute-all` dagi `except` ro'yxatisiz
    (shu paytda kirgan boshqa o'quvchi tasodifan ovozsiz qolmaydi). `mic_revoked` faqat shu o'quvchiga boradi."""
    import uuid

    try:
        student_id = str(uuid.UUID(str(student_id)))
    except (ValueError, TypeError, AttributeError):
        raise ValidationError({'student_id': _("O'quvchi ID noto'g'ri.")})
    if student_id == str(teacher.id):
        raise ValidationError({'student_id': _("O'zingizni o'chirib bo'lmaydi.")})
    return restrict_media(teacher=teacher, lesson_id=lesson_id, kind=kind, only_ids=[student_id], request=request) > 0


def mute_all(*, teacher: User, lesson_id, except_ids=None, request=None) -> int:
    """Hammani ovozsiz qiladi (mikrofon ruxsati ham qaytarib olinadi — `restrict_media`)."""
    return restrict_media(teacher=teacher, lesson_id=lesson_id, kind='audio', except_ids=except_ids, request=request)


def release_media(*, user: User, lesson_id, kind, request=None) -> dict:
    """O'quvchi ruxsat berilgan mikrofon/kamerani O'ZI o'chirdi -> ruxsat ham olinadi (bir martalik ruxsat): qayta yoqish uchun yana
    so'rov yuboradi. "Ochiq" rejim yoqilgan bo'lsa ruxsat olinmaydi. Frontend o'chirgach shuni chaqiradi."""
    kind = _media_kind(kind)
    try:
        lesson = Lesson.objects.select_related('course').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    if not lesson.course.enrollments.filter(student=user, status=Enrollment.Status.APPROVED).exists():
        raise PermissionDenied(_("Bu darsga kirish huquqingiz yo'q."))
    if (kind == 'audio' and lesson.open_mic) or (kind == 'video' and lesson.open_camera):
        return {'revoked': False, 'open': True}
    if kind == 'screen':
        _end_screen_access(lesson.id, 'student', user.id)
    identity = f'user-{user.id}'
    try:
        touched = asyncio.run(_revoke_media(lesson.room_name, kind, set(), only={identity}, mute=False))
    except Exception as exc:  # noqa: BLE001 — o'quvchi interfeysini buzmaymiz
        import logging

        logging.getLogger('apps').warning('release_media LiveKit xatosi: %s', exc)
        return {'revoked': False, 'open': False}
    if touched:
        _broadcast(lesson.id, f"broadcast_{_MEDIA[kind]['event']}", str(user.id))
        audit.record(action=f'room.release_{_MEDIA[kind]["label"]}', actor=user, target=lesson, request=request)
    return {'revoked': bool(touched), 'open': False}


def media_mode(*, lesson: Lesson) -> dict:
    return {'open_mic': lesson.open_mic, 'open_camera': lesson.open_camera}


def set_media_mode(*, teacher: User, lesson_id, open_mic=None, open_camera=None, request=None) -> dict:
    """"Hammaga mikrofon ochiq" / "Hammaga kamera ochiq" almashtirgichlari. Yoqilganda hozirgi o'quvchilarga ruxsat qo'shiladi (keyin
    kirganlar tokenda oladi); o'chirilganda yoqilgan mikrofon/kameralar o'chiriladi va ruxsat qaytarib olinadi (egasi bilan kelishilgan
    ochiq savol 3 bo'yicha taklif: ha, hammani cheklashdagidek)."""
    from apps.accounts import consent

    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    changes = {}
    for field, kind, value in (('open_mic', 'audio', open_mic), ('open_camera', 'video', open_camera)):
        if value is None:
            continue
        if not isinstance(value, bool):
            raise ValidationError({field: _("true yoki false bo'lishi kerak.")})
        if value != getattr(lesson, field):
            changes[field] = (kind, value)
    skip = {f'user-{teacher.id}', f'user-{lesson.course.teacher_id}'}
    if lesson.host_delegate_id:
        skip.add(f'user-{lesson.host_delegate_id}')
    touched_by_kind = {}
    for field, (kind, value) in changes.items():
        if value:
            denied = set()
            if kind == 'video':
                student_ids = list(lesson.course.enrollments.filter(status=Enrollment.Status.APPROVED).values_list('student_id', flat=True))
                denied = {f'user-{i}' for i in consent.denied_student_ids(student_ids, 'camera')}
            _run_livekit(lambda k=kind, d=denied: _open_media(lesson.room_name, k, skip, d), lesson, f'open_media({kind})')
        else:
            touched_by_kind[kind] = _run_livekit(lambda k=kind: _revoke_media(lesson.room_name, k, skip), lesson, f'close_media({kind})')
    for field, (_kind, value) in changes.items():
        setattr(lesson, field, value)
    if changes:
        lesson.save(update_fields=[*changes, 'updated_at'])
        for kind, identities in touched_by_kind.items():
            for identity in identities:
                _broadcast(lesson.id, f"broadcast_{_MEDIA[kind]['event']}", _student_id(identity))
        _broadcast(lesson.id, 'broadcast_media_mode', lesson.open_mic, lesson.open_camera)
        audit.record(action='room.media_mode', actor=teacher, target=lesson, meta=media_mode(lesson=lesson), request=request)
    return media_mode(lesson=lesson)


HOST_PRESENCE_TTL = 15  # soniya: ko'p o'quvchi so'raydi, LiveKit har safar chaqirilmaydi


def _room_identities(room_name: str) -> set:
    """LiveKit xonasida hozir turganlar."""
    from livekit.protocol.room import ListParticipantsRequest

    async def _list():
        client = LiveKitAPI(url=_livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET)
        try:
            request = ListParticipantsRequest(room=room_name)
            listing = await asyncio.wait_for(client.room.list_participants(request), timeout=2)
            return {p.identity for p in listing.participants}
        finally:
            await client.aclose()

    return asyncio.run(_list())


def _host_in_room(lesson: Lesson) -> bool:
    """O'qituvchi xonadami. LiveKit javob bermasa — "ha" (son avvalgidek qoladi)."""
    key = f'live:host-present:{lesson.id}'
    present = cache.get(key)
    if present is None:
        try:
            present = f'user-{lesson.course.teacher_id}' in _room_identities(lesson.room_name)
        except Exception as exc:  # noqa: BLE001
            logging.getLogger('apps').info('presence: LiveKit javob bermadi: %s', exc)
            present = True
        cache.set(key, present, HOST_PRESENCE_TTL)
    return present


def lesson_presence(*, user: User, lesson_id) -> dict:
    """"N kishi darsda": hozir xonada bo'lganlar (kirgan va hali chiqmagan o'quvchilar + dars jonli bo'lsa o'qituvchi)
    va ularning avatarlari (ko'pi bilan 5 ta). O'qituvchi xonadan chiqqan bo'lsa sanalmaydi."""
    from apps.lessons import selectors as lesson_selectors

    lesson = lesson_selectors.lessons_for(user).select_related('course', 'course__teacher').filter(pk=lesson_id).first() \
        if _is_uuid(lesson_id) else None
    if lesson is None:
        raise NotFound(_('Dars topilmadi.'))
    people = [
        row.student for row in
        lesson.attendances.filter(joined_at__isnull=False, left_at__isnull=True).select_related('student')
    ]
    if lesson.status == Lesson.Status.LIVE and _host_in_room(lesson):
        people.insert(0, lesson.course.teacher)
    avatars = [person.avatar.url for person in people if person.avatar][:5]
    return {'count': len(people), 'avatars': avatars, **media_mode(lesson=lesson)}


def lesson_waiting(*, user: User, lesson_id) -> dict:
    """Darsga kirish ekrani ("7 / 9 o'quvchi kutmoqda"): xonaga allaqachon kirgan, hali chiqmagan o'quvchilar.
    `students` (ism va avatar) — faqat kurs o'qituvchisiga; o'quvchiga faqat sonlar."""
    from apps.lessons import selectors as lesson_selectors

    lesson = lesson_selectors.lessons_for(user).select_related('course').filter(pk=lesson_id).first() \
        if _is_uuid(lesson_id) else None
    if lesson is None:
        raise NotFound(_('Dars topilmadi.'))
    people = [
        row.student for row in
        lesson.attendances.filter(joined_at__isnull=False, left_at__isnull=True).select_related('student')
        .order_by('joined_at')
    ]
    total = Enrollment.objects.filter(course=lesson.course, status=Enrollment.Status.APPROVED).count()
    data = {'waiting_count': len(people), 'total_count': total, 'students': []}
    if is_room_host(user, lesson):
        data['students'] = [{
            'id': str(person.id), 'name': person.get_full_name() or person.username,
            'avatar': person.avatar.url if person.avatar else None,
        } for person in people]
    return data


def lesson_signals(*, teacher: User, lesson_id) -> dict:
    """O'qituvchi uchun YENGIL holat: oynadan chiqib ketgan o'quvchilar va javob kutayotgan mikrofon/kamera so'rovlari.
    Ilgari frontend buni butun doskani (yuzlab kilobayt) har 2 soniyada so'rab olardi."""
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    return {
        'away_students': away_students(lesson),
        'pending_mic_requests': pending_mic_requests(lesson),
        'pending_camera_requests': pending_camera_requests(lesson),
    }


def _is_uuid(value) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


def is_room_host(user: User, lesson: Lesson) -> bool:
    """Xonani boshqaradi: kurs o'qituvchisi yoki jonli darsda unga topshirilgan tashkilotchi (2026-12-06)."""
    if lesson.course.teacher_id == user.id:
        return True
    return lesson.host_delegate_id == user.id and lesson.status == Lesson.Status.LIVE


def _get_owned_lesson(*, teacher: User, lesson_id) -> Lesson:
    """Xonani boshqarish amallari uchun: kurs o'qituvchisi yoki jonli darsdagi tashkilotchi (`host_delegate`)."""
    try:
        lesson = Lesson.objects.select_related('course').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    if not is_room_host(teacher, lesson):
        raise PermissionDenied(_("Faqat kurs o'qituvchisi shu amalni bajara oladi."))
    return lesson


def _get_teacher_lesson(*, teacher: User, lesson_id) -> Lesson:
    """Faqat kurs o'qituvchisining o'zi (tashkilotchi emas): topshirish va qaytarib olish."""
    try:
        lesson = Lesson.objects.select_related('course', 'host_delegate').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi shu amalni bajara oladi."))
    return lesson


def _host_dict(lesson: Lesson) -> dict | None:
    user = lesson.host_delegate if lesson.status == Lesson.Status.LIVE else None
    if user is None:
        return None
    return {'id': str(user.id), 'name': user.get_full_name() or user.username}


async def _set_sources(room_name: str, identity: str, sources: list) -> bool:
    """Bitta ishtirokchining nashr ruxsatlari. Xonada bo'lmasa `False` (keyingi tokenida baribir to'g'ri ruxsat oladi)."""
    client = LiveKitAPI(url=_livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET)
    try:
        await client.room.update_participant(UpdateParticipantRequest(
            room=room_name, identity=identity,
            permission=ParticipantPermission(
                can_subscribe=True, can_publish=bool(sources), can_publish_data=True, can_publish_sources=[TrackSource.Value(s.upper()) for s in sources],
            ),
        ))
        return True
    except Exception:  # noqa: BLE001 — ishtirokchi xonada yo'q (chiqib ketgan) yoki LiveKit javob bermadi
        return False
    finally:
        await client.aclose()


def _apply_sources(lesson: Lesson, user_id, sources: list) -> None:
    try:
        asyncio.run(_set_sources(lesson.room_name, f'user-{user_id}', sources))
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').warning('tashkilotchi ruxsatlari LiveKit\'da yangilanmadi (lesson %s)', lesson.id, exc_info=True)


def transfer_host(*, teacher: User, lesson_id, student_id, request=None) -> dict:
    """O'qituvchi jonli darsdan chiqib ketayotib boshqarishni o'quvchiga topshiradi (2026-12-06). O'quvchi xonada o'qituvchi
    huquqlarini oladi: mikrofon/kamera/ekran (o'zi ham), boshqalarga ruxsat berish, ovozsiz qilish, chetlatish, doska.
    Darsni yakunlash o'qituvchida qoladi. Boshqa tashkilotchi bo'lsa, almashtiriladi."""
    lesson = _get_teacher_lesson(teacher=teacher, lesson_id=lesson_id)
    if lesson.status != Lesson.Status.LIVE:
        raise ValidationError({'detail': _('Dars jonli emas.')})
    student = User.objects.filter(pk=student_id if _is_uuid(student_id) else None, is_active=True).first()
    if student is None or not lesson.course.enrollments.filter(student=student, status=Enrollment.Status.APPROVED).exists():
        raise ValidationError({'student_id': _("Bu o'quvchi guruhda yo'q.")})
    if LessonBan.objects.filter(lesson=lesson, student=student).exists():
        raise ValidationError({'student_id': _("Bu o'quvchi darsdan chetlatilgan.")})
    previous = lesson.host_delegate
    lesson.host_delegate = student
    lesson.save(update_fields=['host_delegate'])
    if previous is not None and previous.pk != student.pk:
        _apply_sources(lesson, previous.pk, _open_sources(lesson, previous))
    _apply_sources(lesson, student.pk, list(TEACHER_PUBLISH_SOURCES))
    audit.record(action='room.host_transfer', actor=teacher, target=lesson, meta={'student_id': str(student.pk)}, request=request)
    host = _host_dict(lesson)
    _broadcast(lesson.id, 'broadcast_host_changed', host)
    return {'host': host}


def reclaim_host(*, teacher: User, lesson_id, request=None) -> dict:
    """O'qituvchi qaytib kirib, tashkilotchidan huquqlarni qaytarib oladi: o'quvchi oddiy ruxsatlariga (ochiq rejim bo'lsa
    shu manbalar) qaytadi."""
    lesson = _get_teacher_lesson(teacher=teacher, lesson_id=lesson_id)
    previous = lesson.host_delegate
    if previous is None:
        return {'host': None}
    lesson.host_delegate = None
    lesson.save(update_fields=['host_delegate'])
    _apply_sources(lesson, previous.pk, _open_sources(lesson, previous))
    audit.record(action='room.host_reclaim', actor=teacher, target=lesson, meta={'student_id': str(previous.pk)}, request=request)
    _broadcast(lesson.id, 'broadcast_host_changed', None)
    return {'host': None}


def invite_to_lesson(*, teacher: User, lesson_id, student_id=None, request=None) -> int:
    """O'quvchiga (yoki student_id berilmasa — kursga APPROVED yozilgan
    HAMMAGA) "dars boshlandi, kiring" bildirishnomasini yuboradi.

    Faqat ogohlantirish — o'quvchi xonaga baribir o'zi token so'rab kiradi
    (room.token ruxsati bo'lsa allaqachon kira oladi); bu shunchaki uni
    xabardor qiladi.
    """
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)

    if lesson.status != Lesson.Status.LIVE:  # xabar "darsi boshlandi" deydi, o'quvchi esa jonli bo'lmagan darsga kira olmaydi
        raise ValidationError({'detail': _('Dars jonli emas.')})
    qs = lesson.course.enrollments.filter(
        status=Enrollment.Status.APPROVED, student__is_active=True,
    ).exclude(student__in=LessonBan.objects.filter(lesson=lesson).values('student')).select_related('student')
    if student_id:
        qs = qs.filter(student_id=student_id)
        if not qs.exists():
            raise NotFound(_("O'quvchi bu kursga yozilmagan."))
    students = [e.student for e in qs]
    if not students:
        return 0

    from apps.notifications.services import send_event

    send_event(
        sender=teacher, recipients=students, kind='lesson_invite', link_type='lesson', link_id=str(lesson.id), request=request,
        description=lambda: _('«%(title)s» darsi boshlandi — hoziroq kiring.') % {'title': lesson.title or lesson.course.title},
    )
    audit.record(
        action='lesson.invite', actor=teacher, target=lesson,
        meta={'student_count': len(students)}, request=request,
    )
    return len(students)


def _remove_from_room(lesson: Lesson, student_id) -> bool:
    """Ishtirokchini jonli xonadan chiqaradi. `True` — u xonada yo'qligi aniq; `False` — LiveKit javob bermadi."""
    async def _remove():
        from livekit.protocol.room import RoomParticipantIdentity

        client = LiveKitAPI(url=_livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET)
        try:
            await client.room.remove_participant(RoomParticipantIdentity(room=lesson.room_name, identity=f'user-{student_id}'))
        finally:
            await client.aclose()

    try:
        asyncio.run(_remove())
    except Exception as exc:  # noqa: BLE001 — chaqiruvchining asosiy amali (ban, guruhdan chiqarish) baribir saqlangan
        if not (isinstance(exc, ServerError) and exc.code == ServerErrorCode.NOT_FOUND):
            logging.getLogger('apps').warning(
                "o'quvchi xonadan chiqarilmagan bo'lishi mumkin (dars %s)", lesson.id, exc_info=True)
            return False
    return True


def leave_live_rooms(*, course_id, student_id) -> None:
    """Guruhdan chiqarilgan o'quvchini shu guruhning jonli darsidan ham chiqaradi: tokeni hali amal qiladi, o'zi chiqmaydi."""
    for lesson in Lesson.objects.filter(course_id=course_id, status=Lesson.Status.LIVE).exclude(room_name=''):
        if lesson.host_delegate_id == student_id:
            lesson.host_delegate = None
            lesson.save(update_fields=['host_delegate'])
            _broadcast(lesson.id, 'broadcast_host_changed', None)
        _end_screen_access(lesson.id, 'removed', student_id)
        _remove_from_room(lesson, student_id)


def ban_participant(*, teacher: User, lesson_id, student_id, request=None) -> bool:
    """O'quvchini darsdan chetlashtiradi: hozir xonada bo'lsa darhol chiqarib
    yuboradi (LiveKit), va LessonBan yaratib qayta kirishini bloklaydi
    (issue_room_token shu jadvalni tekshiradi). Talaba hozir ulanmagan
    bo'lsa ham — ban baribir saqlanadi, keyingi token so'rovi rad etiladi.

    Qaytaradi: `True` — o'quvchi xonada yo'qligi aniq; `False` — LiveKit javob
    bermadi, u hali xonada bo'lishi mumkin (ban saqlangan).
    """
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    try:
        student = User.objects.get(pk=student_id, role=User.Role.STUDENT)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'quvchi topilmadi."))

    LessonBan.objects.get_or_create(lesson=lesson, student=student, defaults={'banned_by': teacher})
    if lesson.host_delegate_id == student.id:  # chetlatilgan o'quvchi tashkilotchi bo'lib qolmaydi
        lesson.host_delegate = None
        lesson.save(update_fields=['host_delegate'])
        _broadcast(lesson.id, 'broadcast_host_changed', None)
    _end_screen_access(lesson.id, 'banned', student.id)
    _broadcast(lesson.id, 'close_for_user', student.id)

    removed = _remove_from_room(lesson, student.id)
    audit.record(
        action='room.ban', actor=teacher, target=lesson,
        meta={'student_id': str(student.id), 'removed': removed}, request=request,
    )
    return removed


def unban_participant(*, teacher: User, lesson_id, student_id, request=None) -> bool:
    """Chetlashtirishni bekor qiladi — o'quvchi qayta token so'rab kira oladi."""
    lesson = _get_owned_lesson(teacher=teacher, lesson_id=lesson_id)
    deleted, _details = LessonBan.objects.filter(lesson=lesson, student_id=student_id).delete()
    if deleted:
        audit.record(
            action='room.unban', actor=teacher, target=lesson,
            meta={'student_id': str(student_id)}, request=request,
        )
    return bool(deleted)


# ── Dars video yozuvi (brauzerdan video + audio, chunked upload) ───────────
# EduTech.docx: "dars video zapisi avtomatik saqlansin — o'qituvchi guruhni
# o'chirmaguncha". 2026-08-28 optimallashtirish, 2-bosqich: video ENDI HAM
# server-tomon Track Egress orqali EMAS — audio kabi TO'LIQ o'qituvchi
# brauzeridan keladi. Sabab: Track Egress FAQAT bitta trackni (kamera YOKI
# ekran) yoza olardi, dars davomida almashtirishni qo'llab-quvvatlamas edi.
# Brauzerning o'zi ekranini (`getDisplayMedia` — LiveKit sahifasining o'zi,
# "print screen" kabi) yozib olsa — kim gapirsa, kim ekran ulashsa, kim
# kamerasini yoqsa — HAMMASI tabiiy ravishda ko'rinadi, serverda tanlov/
# almashtirish mantig'i kerak emas, va CPU endi VIDEO uchun HAM deyarli 0.
#
# Video va audio ikkalasi ham bo'lak-bo'lak (chunk) yuklanadi (apps.lessons
# .services.upload_recording_video_chunk/upload_recording_audio_chunk).
# Ikkalasi ham tayyor bo'lgach, fon jarayonida `ffmpeg`da vaqt farqiga
# moslab (qayta kodlashsiz) WebM faylga birlashtiriladi. Faqat BITTASI
# kelsa (ikkinchisi hech qachon kelmasa — brauzer qulab qolgan, ruxsat
# berilmagan) — MAVJUD bo'lgani bilan yakunlanadi, butunlay yo'qotilmaydi.
#
# 2026-09-05: avval har bir merge uchun cheklovsiz `threading.Thread`
# ochilardi — yuzlab dars bir vaqtda (masalan hammasi 18:00da) tugasa,
# yuzlab thread + ffmpeg protsess + DB ulanish bir zumda ochilib ketardi
# (backpressure yo'q). Endi belgilangan sondagi worker'li navbat orqali —
# ortiqchasi navbatda kutadi, server bir vaqtning o'zida zarba yemaydi.
_MERGE_WORKERS = int(os.environ.get('RECORDING_MERGE_WORKERS', '8'))
_merge_executor = ThreadPoolExecutor(max_workers=_MERGE_WORKERS, thread_name_prefix='recording-merge')


def _run_merge_in_pool(recording_pk) -> None:
    """`_merge_executor`ga yuboriladigan qobiq — pool'dagi thread QAYTA
    ISHLATILADI (bir martalik `threading.Thread`dan farqli), shuning uchun
    oldingi vazifadan qolgan Django DB ulanishi shu yerda tozalanadi
    ("the connection is closed" xatosining oldi olinadi). `_merge_recording`
    o'zi buni bilmaydi — u to'g'ridan-to'g'ri (masalan testlarda, joriy
    thread/tranzaksiyada) ham chaqirilishi mumkin, shu sabab tozalash
    faqat SHU qobiqda, pool orqali ishga tushganda qo'llanadi."""
    from django.db import close_old_connections

    close_old_connections()
    try:
        _merge_recording(recording_pk)
    finally:
        close_old_connections()


def end_room(lesson: Lesson) -> None:
    """LiveKit xonasini BUTUNLAY o'chiradi — barcha ishtirokchilarni (video/
    audio) bir vaqtda uzadi. Dars rejalashtirilgan vaqti tugab, avtomatik
    yakunlanganda ishlatiladi (apps.lessons.services.auto_finish_expired_lessons) —
    o'qituvchi qo'lda "tugatish"ni bosmagan bo'lsa ham, xona cheksiz ochiq
    qolib ketmasin. Xona allaqachon bo'sh/yo'q bo'lsa ham xato bermaydi
    (best-effort)."""
    import logging

    async def _delete():
        from livekit.protocol.room import DeleteRoomRequest

        client = LiveKitAPI(
            url=_livekit_http_url(),
            api_key=settings.LIVEKIT_API_KEY,
            api_secret=settings.LIVEKIT_API_SECRET,
        )
        try:
            await client.room.delete_room(DeleteRoomRequest(room=lesson.room_name))
        finally:
            await client.aclose()

    try:
        asyncio.run(_delete())
    except Exception as exc:  # noqa: BLE001 — xona allaqachon yo'q bo'lishi mumkin
        logging.getLogger('apps').info('end_room: %s', exc)


def close_finished_lesson_rooms() -> int:
    """Tugagan/bekor qilingan darsning LiveKit xonasi hamon ochiq bo'lsa (eski token bilan qayta ulangan odam xonani qayta
    yaratib yuboradi) — xonani yopadi. Qaytaradi: yopilgan xonalar soni. Cron har daqiqa (Trello 84). LiveKit javob bermasa
    jim o'tadi (keyingi siklda qayta uriniladi)."""
    import logging

    from livekit.protocol.room import ListRoomsRequest

    async def _list():
        client = LiveKitAPI(url=_livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET)
        try:
            result = await client.room.list_rooms(ListRoomsRequest())
            return [room.name for room in result.rooms if room.name.startswith('lesson-') and room.num_participants > 0]
        finally:
            await client.aclose()

    try:
        names = asyncio.run(_list())
    except Exception as exc:  # noqa: BLE001
        logging.getLogger('apps').info('close_finished_lesson_rooms: LiveKit javob bermadi: %s', exc)
        return 0
    if not names:
        return 0
    finished = Lesson.objects.filter(
        room_name__in=names, status__in=(Lesson.Status.FINISHED, Lesson.Status.CANCELLED),
    ).values_list('room_name', flat=True)
    closed = 0
    for name in finished:
        from types import SimpleNamespace
        end_room(SimpleNamespace(room_name=name))
        logging.getLogger('apps').warning("Tugagan dars xonasi qayta ochilgan edi, yopildi: %s", name)
        closed += 1
    return closed


# O'qituvchi "Yakunlash"ni bosgach xona shuncha soniyadan keyin yopiladi (2026-10-30): o'qituvchining brauzeri shu vaqt ichida
# yozuvni yakunlab (finalize so'rovlari), sahifadan chiqib ulguradi — aks holda uning o'z ulanishi uzilishi bilan chiqish ikki
# marta ishga tushardi. O'quvchilar esa xonadan o'zi chiqadi va baho oynasini ko'radi (ROOM_DELETED).
ROOM_CLOSE_DELAY_SECONDS = 5


def schedule_room_close(room_name: str, delay: float = ROOM_CLOSE_DELAY_SECONDS) -> None:
    """Dars yakunlangach LiveKit xonasini `delay` soniyadan keyin yopadi. Oldin faqat avto-yakunlash xonani yopardi:
    o'qituvchi qo'lda tugatsa, o'quvchilar xonada qolib ketardi. Alohida yengil taymer (umumiy fon-oqim havzasi push/xatlar
    uchun — unda uxlab turish ularni kechiktirardi); jarayon shu soniyalarda o'chsa, holat avvalgidek (xona o'zi yopilmaydi)."""
    import threading
    from types import SimpleNamespace

    timer = threading.Timer(delay, end_room, args=(SimpleNamespace(room_name=room_name),))
    timer.daemon = True
    timer.start()


def maybe_start_merge(lesson_id) -> None:
    """Video va audio (ikkalasi ham brauzerdan yuklangan) tayyor bo'lsa —
    belgilangan sondagi worker'li fon navbatiga (`_merge_executor`) qo'yib,
    ffmpeg bilan birlashtiradi. Ikkala tomondan ham (video finalize va audio
    finalize) chaqiriladi; DB-level atomik status o'tishi (RECORDING ->
    MERGING) ikki marta ishga tushishining oldini oladi."""
    from apps.lessons.models import LessonRecording

    recording = LessonRecording.objects.select_related('lesson').filter(lesson_id=lesson_id).first()
    if recording is None:
        return
    if recording.lesson.status == Lesson.Status.LIVE:
        # Dars davom etyapti (2026-12-19): ekran ulashish to'xtab, brauzer "tugadi" desa ham yozuv yopilmaydi — aks holda darsning
        # birinchi qismi guruhga ketib, qolgani yozuvga kirmay qolardi. Birlashtirish dars tugagach (`finish_lesson`) boshlanadi
        return
    if not (recording.video_ready_at and recording.audio_finalized_at):
        return
    if not (recording.video_file_name and recording.audio_file_name):
        return
    from . import egress
    if egress.waiting(recording):
        return  # server yozuvi (Egress) yakunlanishi kutilmoqda — brauzer bo'laklari faqat u fayl bermasa ishlatiladi
    updated = LessonRecording.objects.filter(
        pk=recording.pk, status=LessonRecording.Status.RECORDING,
    ).update(status=LessonRecording.Status.MERGING, updated_at=timezone.now())  # `MERGE_STUCK_AFTER` shu paytdan sanaladi
    if not updated:
        return  # allaqachon merge boshlangan/tugagan
    _merge_executor.submit(_run_merge_in_pool, recording.pk)


MERGE_MAX_ATTEMPTS = 3
MERGE_STUCK_AFTER = timedelta(minutes=20)  # `MERGING` shundan uzoq tursa — merge jarayoni o'lgan (masalan deploy)
FILE_IDLE_AFTER = timedelta(minutes=5)     # fayl shuncha vaqt o'zgarmagan bo'lsa — yuklash tugagan
FINALIZED_IDLE_AFTER = timedelta(minutes=1)  # brauzer ikkala tomonni ham "tugadi" degan bo'lsa shuncha kutish yetarli


def _usable(path) -> bool:
    return bool(path) and path.exists() and path.stat().st_size > 0


def recover_recordings(*, now=None, limit: int = 3) -> dict:
    """Qotib qolgan yoki xato bilan tugagan yozuvlarni (xom fayllari diskda bo'lsa) qayta birlashtiradi.

    Sabablar: merge jarayoni deploy/qayta ishga tushish paytida o'ldi (`MERGING`da qolib, keyin `FAILED` bo'ldi);
    o'qituvchi brauzeri "tugadi" demasdan yopilib qoldi. Qoidalar: faqat YAKUNLANGAN dars, har yozuvga ko'pi bilan
    `MERGE_MAX_ATTEMPTS` urinish, fayllar `FILE_IDLE_AFTER` dan beri o'zgarmagan bo'lishi kerak, har ishga tushishda ko'pi
    bilan `limit` ta yozuv (server yuklanmasligi uchun). Birlashtirish odatdagidek `-c copy` (qayta kodlashsiz — yengil).
    Qaytaradi: `{merged, single, repaired, skipped}`."""
    import logging

    from django.db.models import F, Q

    from apps.lessons.models import LessonRecording

    now = now or timezone.now()
    report = {'merged': 0, 'single': 0, 'repaired': 0, 'skipped': 0}
    candidates = (
        LessonRecording.objects.select_related('lesson')
        .filter(lesson__status=Lesson.Status.FINISHED, merge_attempts__lt=MERGE_MAX_ATTEMPTS)
        .filter(
            Q(status=LessonRecording.Status.MERGING, updated_at__lt=now - MERGE_STUCK_AFTER)
            | Q(status=LessonRecording.Status.FAILED)
            # Dars majburan yakunlangan, lekin birlashtirish boshlanmagan (sayt serveri fayllarga ega emas) — fayllar
            # `FILE_IDLE_AFTER` dan beri o'zgarmagan bo'lsagina olinadi (pastda)
            | Q(status=LessonRecording.Status.RECORDING, updated_at__lt=now - FILE_IDLE_AFTER)
            | Q(status=LessonRecording.Status.RECORDING, updated_at__lt=now - FINALIZED_IDLE_AFTER,
                video_ready_at__isnull=False, audio_finalized_at__isnull=False)
        )
        .order_by('updated_at')
    )
    # Queryni kesmaymiz: fayli yo'q yozuvlar o'zgarmaydi va eng eski bo'lib qolaveradi — kesilgan ro'yxatni to'ldirib,
    # yangiroq tiklanadigan yozuvlarga navbat bermas edi. Cheklov faqat bajarilgan ishga (pastdagi `limit`)
    from . import egress
    for recording in candidates:
        if sum(report[k] for k in ('merged', 'single', 'repaired')) >= limit:
            break
        if egress.waiting(recording):
            continue  # server yozuvi (Egress) yakunlanishini `sync_egress` kutyapti
        root = settings.RECORDINGS_DIR
        video = root / recording.video_file_name if recording.video_file_name else None
        audio = root / recording.audio_file_name if recording.audio_file_name else None
        final = root / recording.file_name if recording.file_name else None
        # Yakuniy fayl bor, faqat holat noto'g'ri qolgan — shunchaki to'g'rilaymiz
        if _usable(final):
            LessonRecording.objects.filter(pk=recording.pk).update(status=LessonRecording.Status.COMPLETED, error='')
            report['repaired'] += 1
            continue
        has_video, has_audio = _usable(video), _usable(audio)
        if not (has_video or has_audio):
            report['skipped'] += 1
            continue
        finalized = recording.video_ready_at and recording.audio_finalized_at
        idle_cutoff = now.timestamp() - (FINALIZED_IDLE_AFTER if finalized else FILE_IDLE_AFTER).total_seconds()
        if any(p.stat().st_mtime > idle_cutoff for p in (video, audio) if _usable(p)):
            report['skipped'] += 1  # fayl hali yangilanyapti — o'qituvchi hamon yuklayotgan bo'lishi mumkin
            continue
        claimed = LessonRecording.objects.filter(pk=recording.pk, status=recording.status, merge_attempts=recording.merge_attempts).update(
            merge_attempts=F('merge_attempts') + 1, error='',
            updated_at=timezone.now(),  # `check_failed_recordings` hozir ishlanayotgan yozuvni "qotib qolgan" demasin
        )
        if not claimed:
            continue  # boshqa jarayon allaqachon oldi
        logging.getLogger('apps').warning(
            'recording %s qayta tiklanmoqda (urinish %d, holat %s)', recording.pk, recording.merge_attempts + 1, recording.status,
        )
        if has_video and has_audio:
            LessonRecording.objects.filter(pk=recording.pk).update(
                status=LessonRecording.Status.MERGING,
                video_ready_at=recording.video_ready_at or now, audio_finalized_at=recording.audio_finalized_at or now,
            )
            _merge_recording(recording.pk)
            report['merged'] += 1
        else:
            # Faqat bitta tomon fayli bor: yo'q tomonning nomini tozalab, mavjudi bilan yakunlaymiz
            gone, name = ('audio', recording.audio_file_name) if not has_audio else ('video', recording.video_file_name)
            lost = {}
            if name:  # nomi bor, fayli yo'q yoki bo'sh — bu "faqat bir tomon yozilgan" emas, yozuvning yarmi yo'qolgan
                message = f"{name}: {gone} fayli topilmadi yoki bo'sh, yozuv faqat ikkinchi tomon bilan yakunlandi"
                logging.getLogger('apps').error('recording %s: %s', recording.pk, message)
                lost['merge_warning'] = _joined([*([recording.merge_warning] if recording.merge_warning else []), message])
            LessonRecording.objects.filter(pk=recording.pk).update(
                status=LessonRecording.Status.RECORDING, **{f'{gone}_file_name': ''}, **lost,
            )
            finalize_single_side(recording.lesson_id)
            report['single'] += 1
    return report


def finalize_single_side(lesson_id) -> None:
    """Video YOKI audiodan faqat BITTASI keladi, ikkinchisi HECH QACHON
    kelmaydi (brauzer qulab qolgan, ruxsat berilmagan va h.k.) — mavjud
    bo'lgan tomon bilan yakunlaydi, butunlay yo'qotmaydi. Ikkala
    yo'nalish uchun ham ishlaydi (faqat video, yoki faqat audio).
    `maybe_start_merge`ga o'xshab, atomik DB guard ikki marta ishlashning
    oldini oladi. Chaqiruvchi (`apps.lessons.services.recording_info`)
    qancha kutish kerakligini o'zi hisoblaydi."""
    import logging

    from apps.lessons.models import LessonRecording

    recording = LessonRecording.objects.filter(lesson_id=lesson_id).first()
    if recording is None:
        return
    from . import egress
    if egress.waiting(recording):
        return
    if recording.video_file_name and not recording.audio_file_name:
        source, label, kind, sessions = recording.video_file_name, "video-only (audio yo'q)", 'video', recording.video_sessions
    elif recording.audio_file_name and not recording.video_file_name:
        source, label, kind, sessions = recording.audio_file_name, "audio-only (video yo'q)", 'audio', recording.audio_sessions
    else:
        return
    path = settings.RECORDINGS_DIR / source
    if not path.exists():
        return
    # Merge bo'lmasa ham (yagona tomon) ko'p-segmentli fayl bo'lishi mumkin
    # — u qidirish/pauzada qotib qolmasin deb shu yerda ham to'g'rilanadi.
    warnings = [recording.merge_warning] if recording.merge_warning else []  # masalan yo'qolgan tomon haqida
    try:
        normalized_path = _normalize_webm(path, sessions, kind, warnings)
    except Exception as exc:  # noqa: BLE001 — yozuv `RECORDING` da jim qotib qolmasin: qayta urinish va admin xabari `FAILED` ga bog'liq
        logging.getLogger('apps').exception('recording %s bir tomonli yakunlanmadi', recording.pk)
        LessonRecording.objects.filter(pk=recording.pk, status=LessonRecording.Status.RECORDING).update(
            status=LessonRecording.Status.FAILED, error=str(exc)[:500],
        )
        return
    updated = LessonRecording.objects.filter(
        pk=recording.pk, status=LessonRecording.Status.RECORDING,
    ).update(file_name=normalized_path.name, status=LessonRecording.Status.COMPLETED, merge_warning=_joined(warnings))
    if updated:
        logging.getLogger('apps').info('recording %s finalized %s', recording.pk, label)
        recording.refresh_from_db()
        recording_became_ready(recording)


_EBML_MAGIC = b'\x1a\x45\xdf\xa3'
_SCAN_BLOCK = 4 * 1024 * 1024
GAP_MIN_SECONDS = 0.5      # bundan qisqa tanaffus ahamiyatsiz (soat/kodlash farqi)
TAIL_MIN_SECONDS = 1.0     # video va ovoz oxiri orasidagi farq shundan oshsa, qisqasi to'ldiriladi
GAP_MAX_SECONDS = 4 * 3600  # bundan katta "tanaffus" — soat xatosi, to'ldirilmaydi
DROPPED_SESSION_MIN_BYTES = 16 * 1024  # o'qilmagan sessiya shundan katta bo'lsa — bo'sh emas, yozuv yo'qolyapti


def _scan_ebml_offsets(path) -> list[int]:
    """Faylda nechta mustaqil EBML (WebM) hujjat borligini bayt offsetlari bo'yicha topadi. Fayl bo'laklab o'qiladi
    (butun fayl xotiraga yuklanmaydi: 90 daqiqalik dars ~800 MB). Odatda faqat bitta (0-offsetda)."""
    offsets, tail, position = [], b'', 0
    with open(path, 'rb') as handle:
        while True:
            block = handle.read(_SCAN_BLOCK)
            if not block:
                break
            data = tail + block
            base = position - len(tail)
            start = 0
            while True:
                idx = data.find(_EBML_MAGIC, start)
                if idx == -1:
                    break
                offsets.append(base + idx)
                start = idx + 1
            tail = data[-(len(_EBML_MAGIC) - 1):]  # chegaradan o'tgan sarlavhani ham topish uchun
            position += len(block)
    return offsets


def _copy_range(source, target, start: int, end: int) -> None:
    with open(source, 'rb') as src, open(target, 'wb') as dst:
        src.seek(start)
        remaining = end - start
        while remaining > 0:
            block = src.read(min(_SCAN_BLOCK, remaining))
            if not block:
                break
            dst.write(block)
            remaining -= len(block)


def _has_ebml_at(path, offset: int) -> bool:
    with open(path, 'rb') as handle:
        handle.seek(offset)
        return handle.read(len(_EBML_MAGIC)) == _EBML_MAGIC


def _is_mp4_at(path, offset: int) -> bool:
    """MP4/M4A hujjat `ftyp` qutisi bilan boshlanadi (telefon MediaRecorder/AVAssetWriter)."""
    with open(path, 'rb') as handle:
        handle.seek(offset)
        return handle.read(8)[4:] == b'ftyp'


def _mp4_documents(path, start: int, end: int) -> tuple[list[int], bool]:
    """`start`..`end` oralig'ida ketma-ket ulangan mustaqil MP4 fayllarning boshlari. Yozgichni har N soniyada to'xtatib-yoqadigan
    mobil ilovada har bo'lak alohida fayl bo'ladi, `ffmpeg` esa faqat birinchisini o'qiydi. Yuqori darajadagi qutilar uzunligi
    bo'yicha sakrab o'tiladi (mazmun o'qilmaydi). Ikkinchi qiymat: qutilar oxirigacha butunmi."""
    offsets, position = [], start
    with open(path, 'rb') as handle:
        while position + 8 <= end:
            handle.seek(position)
            header = handle.read(16)
            size, name = int.from_bytes(header[:4], 'big'), header[4:8]
            if size == 1:
                size = int.from_bytes(header[8:16], 'big')
            if size < 8 or not name.isalnum():
                break
            if name == b'ftyp':
                offsets.append(position)
            position += size
    return offsets or [start], position == end


def _is_standalone_webm(path) -> bool:
    import subprocess

    probe = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=format_name',
         '-of', 'default=noprint_wrappers=1:nokey=1', str(path)],
        capture_output=True, text=True, timeout=30,
    )
    return probe.returncode == 0 and 'matroska' in probe.stdout.lower()


def _media_duration(path) -> float | None:
    """Fayl davomiyligi (soniya). Brauzer (MediaRecorder) yozgan WebM'da davomiylik sarlavhasi bo'lmaydi (`ffprobe`
    `N/A` beradi) — shunda paketlar `-c copy` bilan o'qilib, oxirgi vaqt belgisi olinadi (qayta kodlanmaydi)."""
    import re
    import subprocess

    probe = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1',
         str(path)], capture_output=True, text=True, timeout=60,
    )
    try:
        value = float(probe.stdout.strip())
        if value > 0:
            return value
    except ValueError:
        pass
    result = subprocess.run(
        ['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-c', 'copy', '-f', 'null', '-', '-progress', 'pipe:1'],
        capture_output=True, text=True, timeout=600,
    )
    times = re.findall(r'out_time_us=(\d+)', result.stdout)
    if result.returncode == 0 and times:
        return int(times[-1]) / 1_000_000
    return None


def _stream_info(path, kind: str) -> dict | None:
    import json
    import subprocess

    selector = 'v:0' if kind == 'video' else 'a:0'
    probe = subprocess.run(
        ['ffprobe', '-v', 'error', '-select_streams', selector, '-show_entries',
         'stream=codec_name,width,height,sample_rate,channels', '-of', 'json', str(path)],
        capture_output=True, text=True, timeout=60,
    )
    if probe.returncode != 0:
        return None
    streams = json.loads(probe.stdout or '{}').get('streams') or []
    return streams[0] if streams else None


def _make_filler(kind: str, seconds: float, like, output) -> bool:
    """`like` faylga o'xshash (kodek, o'lcham/kanallar) `seconds` soniyalik to'ldiruvchi WebM yasaydi:
    video uchun — oxirgi kadrning qotib turgan nusxasi (ekran ulashish o'chiq turgan payt; kadr topilmasa qora ekran),
    ovoz uchun — jimlik. Faqat shu qism qayta kodlanadi (juda arzon: kam kadr/past bitreyt). True — tayyor."""
    import subprocess
    import tempfile
    from pathlib import Path

    info = _stream_info(like, kind)
    if not info:
        return False
    seconds = f'{seconds:.3f}'
    if kind == 'video':
        codec = {'vp8': ['-c:v', 'libvpx'], 'vp9': ['-c:v', 'libvpx-vp9', '-row-mt', '1']}.get(info.get('codec_name'))
        width, height = info.get('width'), info.get('height')
        if not (codec and width and height):
            return False
        with tempfile.TemporaryDirectory(dir=settings.RECORDINGS_DIR) as tmp:
            frame = Path(tmp) / 'last.png'
            try:
                subprocess.run(
                    ['ffmpeg', '-y', '-loglevel', 'error', '-sseof', '-2', '-i', str(like), '-an', '-update', '1', str(frame)],
                    capture_output=True, timeout=300,
                )
            except subprocess.TimeoutExpired:
                frame.unlink(missing_ok=True)  # chala yozilgan kadr ishlatilmaydi — qora ekran
            source = (['-loop', '1', '-framerate', '2', '-i', str(frame)] if frame.exists() and frame.stat().st_size
                      else ['-f', 'lavfi', '-i', f'color=c=black:s={width}x{height}:r=2'])
            cmd = ['ffmpeg', '-y', '-loglevel', 'error', *source, '-t', seconds, '-an', *codec,
                   '-b:v', '60k', '-g', '20', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p',
                   '-vf', f'scale={width}:{height}', str(output)]
            return _ran_in_time(cmd, output)
    else:
        rate, channels = info.get('sample_rate') or '48000', int(info.get('channels') or 1)
        layout = 'mono' if channels == 1 else 'stereo'
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'anullsrc=r={rate}:cl={layout}',
               '-t', seconds, '-c:a', 'libopus', '-b:a', '16k', str(output)]
    return _ran_in_time(cmd, output)


def _ran_in_time(cmd: list, output) -> bool:
    """`ffmpeg` buyrug'i vaqtida va fayl bilan tugadimi. Vaqt tugasa istisno emas, False: chaqiruvchi ogohlantirish
    yozadi va yozuv baribir ochiladi."""
    import subprocess
    from pathlib import Path

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        logging.getLogger('apps').warning('ffmpeg vaqtida tugamadi: %s', output)
        return False
    return result.returncode == 0 and Path(output).exists() and Path(output).stat().st_size > 0


def _mkv_append(parts, output) -> bool:
    import subprocess

    cmd = ['mkvmerge', '-q', '-o', str(output), str(parts[0])]
    for part in parts[1:]:
        cmd += ['+', str(part)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    # mkvmerge chiqish kodlari: 0 — xatosiz, 1 — ogohlantirish bilan (muvaffaqiyatli), 2 — xato.
    return result.returncode in (0, 1) and output.exists()


def _to_webm(src, output) -> bool:
    """Telefon yozgan bo'lakni (AAC ovoz; brauzer yozuviga ulanadigan H.264 video) WebM'ga o'giradi (Opus / VP8)."""
    import subprocess
    from pathlib import Path

    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-i', str(src), '-map', '0:v:0?', '-map', '0:a:0?',
           '-c:v', 'libvpx', '-b:v', '2M', '-crf', '12', '-g', '30', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p',
           '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2',
           '-c:a', 'libopus', '-ar', '48000', '-b:a', '64k', '-f', 'webm', str(output)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    return result.returncode == 0 and Path(output).exists() and Path(output).stat().st_size > 0


def _join_phone_video(segment_paths, starts, output) -> bool:
    """Telefon (MP4) video fayllarini bitta MKV ga ulaydi. Kodek va o'lcham bir xil bo'lsa video qayta kodlanmaydi; telefon burilgan
    bo'lsa hammasi eng uzun sessiya kadriga keltiriladi. `starts` — har bo'lakning haqiqiy boshlanish vaqti (yoki None): oradagi
    tanaffus davomiylikka qo'shiladi, unda oxirgi kadr turadi. MKV — H.264/HEVC'ni WebM ko'tarmaydi; MP4 nusxani `transcode` qiladi."""
    import subprocess
    from pathlib import Path

    infos = [_stream_info(segment, 'video') or {} for segment in segment_paths]
    canvas = _video_canvas(infos, [_file_size(segment) for segment in segment_paths])
    if canvas is None:
        return False
    lines, elapsed = ['ffconcat version 1.0'], 0.0
    anchor = starts[0] if starts else None
    for i, segment in enumerate(segment_paths):
        lines.append(f"file '{segment}'")
        duration = _media_duration(segment)
        if duration is None:
            anchor = None  # vaqt chizig'i noma'lum: qolgan tanaffuslar to'ldirilmaydi
            continue
        following = starts[i + 1] if anchor and i + 1 < len(segment_paths) else None
        if following:
            gap = (following - anchor).total_seconds() - elapsed - duration
            if GAP_MIN_SECONDS <= gap <= GAP_MAX_SECONDS:
                duration += gap
        lines.append(f'duration {duration:.3f}')
        elapsed += duration
    listing = Path(output).with_suffix('.txt')
    listing.write_text('\n'.join(lines))
    _codec, width, height = canvas
    if len({(info.get('codec_name'), info.get('width'), info.get('height')) for info in infos}) == 1:
        video = ['-c:v', 'copy']
    else:
        video = ['-vf', f'scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1',
                 '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '26', '-pix_fmt', 'yuv420p']
    sound = ['-c:a', 'aac', '-af', 'aresample=async=1:first_pts=0'] if _stream_info(segment_paths[0], 'audio') else []
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(listing),
           '-map', '0:v:0', '-map', '0:a:0?', *video, *sound, '-f', 'matroska', str(output)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    finally:
        listing.unlink(missing_ok=True)
    return result.returncode == 0 and Path(output).exists() and Path(output).stat().st_size > 0


def _segment_offsets(path, sessions) -> tuple[list[int], bool]:
    """Fayldagi mustaqil WebM (yoki telefondan kelgan MP4) hujjatlarining boshlanish offsetlari. Brauzer yuborgan sessiya ma'lumoti bo'lsa (aniq,
    tekshirilgan) — shu; bo'lmasa (eski mijoz) — fayldan qidiriladi va har nomzod `ffprobe` bilan tasdiqlanadi.
    Ikkinchi qiymat: offsetlar sessiya ma'lumotidan olindimi (u holda vaqt belgilari ham bor)."""
    import tempfile
    from pathlib import Path

    size = path.stat().st_size
    if sessions and len(sessions) > 1:
        offsets = [s.get('offset') for s in sessions]
        if (all(isinstance(o, int) for o in offsets) and offsets[0] == 0
                and offsets == sorted(set(offsets)) and offsets[-1] < size
                and all(_has_ebml_at(path, o) or _is_mp4_at(path, o) for o in offsets)):
            return offsets, True
    if _is_mp4_at(path, 0):
        return [0], False
    raw = _scan_ebml_offsets(path)
    if len(raw) <= 1:
        return raw[:1], False
    bounds = raw + [size]
    offsets = [raw[0]]
    with tempfile.TemporaryDirectory(dir=settings.RECORDINGS_DIR) as tmp:
        for i in range(1, len(raw)):
            candidate = Path(tmp) / f'candidate-{i}.webm'
            _copy_range(path, candidate, raw[i], bounds[i + 1])
            if _is_standalone_webm(candidate):
                offsets.append(raw[i])
            candidate.unlink()
    return offsets, False


def _file_size(path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _even(value) -> int:
    value = int(value)
    return max(2, value - value % 2)


def _video_canvas(infos, weights=None) -> tuple[str, int, int] | None:
    """Sessiyalarning umumiy kadri: (kodek, eni, bo'yi) — eng KATTA (fayl hajmi bo'yicha, ya'ni eng uzoq) sessiyaniki.
    Shunda asosiy sessiya qayta kodlanmaydi; faqat boshqa o'lchamli (odatda qisqa) sessiyalar shu kadrga sig'diriladi.
    O'lcham juft son (yuv420p shuni talab qiladi)."""
    candidates = [(weights[i] if weights else 0, -i, info) for i, info in enumerate(infos)
                  if info and info.get('width') and info.get('height')]
    if not candidates:
        return None
    info = max(candidates, key=lambda item: item[:2])[2]
    return info.get('codec_name'), _even(info['width']), _even(info['height'])


def _conform_video(src, output, codec_name: str, width: int, height: int) -> bool:
    """`src` videoni `width`x`height` kadrga (nisbat saqlanadi, bo'sh joy qora) va `codec_name` kodekka keltiradi.
    Oyna almashtirilganda sessiyalar har xil o'lchamda bo'ladi, `mkvmerge --append` esa o'lchami farq qiladigan
    treklarni ulay olmaydi (2026-11-16). Faqat mos kelmagan sessiya qayta kodlanadi."""
    import subprocess
    from pathlib import Path

    codec = {'vp8': ['-c:v', 'libvpx', '-b:v', '2M', '-crf', '12'],
             'vp9': ['-c:v', 'libvpx-vp9', '-b:v', '0', '-crf', '30', '-row-mt', '1']}.get(codec_name)
    if not codec:
        return False
    vf = (f'scale={width}:{height}:force_original_aspect_ratio=decrease,'
          f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1')
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-i', str(src), '-an', '-vf', vf, *codec, '-g', '30',
           '-deadline', 'good', '-cpu-used', '5', '-pix_fmt', 'yuv420p', '-f', 'webm', str(output)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    return result.returncode == 0 and Path(output).exists() and Path(output).stat().st_size > 0


def _conform_video_segments(segment_paths, tmp_dir) -> list:
    """Bir xil kodek va o'lchamga keltirilgan sessiyalar ro'yxati (tartib saqlanadi). Allaqachon mos bo'lsa — o'zgarmaydi;
    qayta kodlash bajarilmasa sessiya o'z holicha qoladi."""
    import logging

    infos = [_stream_info(path, 'video') for path in segment_paths]
    canvas = _video_canvas(infos, [_file_size(path) for path in segment_paths])
    if canvas is None:
        return list(segment_paths)
    codec, width, height = canvas
    result = []
    for i, (path, info) in enumerate(zip(segment_paths, infos)):
        same = info and info.get('codec_name') == codec and info.get('width') == width and info.get('height') == height
        if same or not info:
            result.append(path)
            continue
        conformed = tmp_dir / f'conformed-{i}.webm'
        if _conform_video(path, conformed, codec, width, height):
            result.append(conformed)
        else:
            logging.getLogger('apps').warning("%s: sessiyani %dx%d ga keltirib bo'lmadi", path.name, width, height)
            result.append(path)
    return result


def _session_start(sessions, index: int):
    from datetime import timezone as dt_timezone

    from django.utils.dateparse import parse_datetime

    try:
        value = sessions[index].get('started_at')
    except (IndexError, AttributeError, TypeError):
        return None
    try:
        parsed = parse_datetime(value) if value else None
    except (TypeError, ValueError):
        return None
    if parsed and timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, dt_timezone.utc)
    return parsed


def _joined(warnings: list) -> str:
    return '\n'.join(warnings)[:1000]


def _warn(warnings, message: str, *, level: str = 'warning') -> None:
    """Yozuv to'liq chiqmasligi mumkin bo'lgan holat: log'ga yoziladi va (ro'yxat berilsa) yozuvning `merge_warning` iga tushadi."""
    import logging

    getattr(logging.getLogger('apps'), level)(message)
    if warnings is not None:
        warnings.append(message)


def _normalize_webm(path, sessions=None, kind=None, warnings=None):
    """Brauzer tarmoq uzilib-ulanganda, ekran ulashish o'chirib-yoqilganda yoki sahifa yangilanganda MediaRecorder
    sessiyasi qayta boshlanadi — natijada bir nechta MUSTAQIL WebM hujjati serverda xom baytlarda ketma-ket ulanib
    qoladi (`upload_recording_*_chunk` shunchaki 'ab' bilan qo'shib boradi). Oddiy demuxer/muxerlar BITTA Segment
    kutadi: ikkinchi hujjatdan keyingi qism vaqt belgisi buzilgan holda o'qiladi (production'da topilgan xato:
    6 daqiqalik yozuvdan atigi ~30 soniyasi tiklangan, qidirish/pauza umuman ishlamagan).

    `mkvmerge --append` (MKVToolNix) ishlatiladi — u bir xil kodekli segmentlarni QAYTA KODLAMASDAN, vaqt belgilarini
    to'g'irlab ulaydi (lossless append). (Avval ffmpeg `-f concat` DEMUXERI sinalgan — ishonchsiz chiqdi, Cues'siz
    bo'laklarning o'z ichidagi davomiyligiga ishonib keyingi segmentni jimgina tashlab yuborgan edi, 2026-09-01.)
    Bitta hujjatli (normal) fayllarga tegilmaydi — o'zgarishsiz qaytariladi.

    DIQQAT (production'da topilgan, 2026-09-01): `1A45DFA3` baytlari siqilgan video ma'lumotlari ICHIDA ham
    TASODIFAN uchrashi mumkin. Sessiya ma'lumoti bo'lmasa har nomzod ffprobe bilan haqiqatan mustaqil WebM sifatida
    tasdiqlanadi; soxtasi oldingi segmentga qo'shib yuboriladi.

    TANAFFUS (2026-10-29): `mkvmerge` segmentlarni orasidagi real vaqt tanaffusisiz ulaydi. Ovoz esa uzluksiz yozilib
    ketsa, video undan tanaffus uzunligicha oldinga siljib qolardi va `-shortest` darsning oxirini kesardi (lokal
    tajribada: 10 soniyalik tanaffus -> 10 soniya siljish). `sessions` (har sessiyaning brauzer soatidagi boshlanishi)
    va `kind` ('video'|'audio') berilsa, har tanaffus o'sha uzunlikdagi to'ldiruvchi bilan (`_make_filler`) to'ldiriladi
    va vaqt chizig'i haqiqiy dars bilan mos qoladi.

    Biror qadam bajarilmasa funksiya baribir yo'l qaytaradi (yozuv butunlay yo'qolmasin), lekin sababni `warnings` ga
    qo'shadi: chaqiruvchi uni `merge_warning` ga yozadi va bunday yozuvning xom fayllari o'chirilmaydi."""
    import logging
    import shutil
    import tempfile
    from pathlib import Path

    if not path.exists():
        return path
    missing = sum(s.get('missing', 0) for s in sessions or [] if isinstance(s, dict))
    if missing:
        _warn(warnings, f"{path.name}: {missing} ta bo'lak serverga yetib kelmagan ({kind})")
    offsets, from_sessions = _segment_offsets(path, sessions)
    phone = any(_is_mp4_at(path, offset) for offset in offsets)
    if len(offsets) <= 1 and not phone:
        return path
    if sessions and len(sessions) > 1 and not from_sessions:
        _warn(warnings, f"{path.name}: sessiya ma'lumoti faylga mos kelmadi, tanaffuslar to'ldirilmadi ({kind})")

    size = path.stat().st_size
    bounds = offsets + [size]
    normalized_path = path.with_name(f'{path.stem}-normalized{path.suffix}')
    starts = [_session_start(sessions, i) for i in range(len(offsets))] if from_sessions else []
    if phone:
        # Bitta sessiya ichida ham bir nechta mustaqil MP4 bo'lishi mumkin: har biri alohida bo'lak, boshlanishi noma'lum (uzluksiz)
        split, split_starts = [], []
        for i, offset in enumerate(offsets):
            documents, whole = _mp4_documents(path, offset, bounds[i + 1]) if _is_mp4_at(path, offset) else ([offset], True)
            if not whole:
                _warn(warnings, f"{path.name}: telefon yozgan fayl oxirigacha yetib kelmagan ({kind})")
            split += documents
            split_starts += [starts[i] if starts else None] + [None] * (len(documents) - 1)
        offsets, bounds = split, split + [size]
        starts = split_starts if from_sessions else []
    with tempfile.TemporaryDirectory(dir=settings.RECORDINGS_DIR) as tmp_dir:
        tmp_dir_path = Path(tmp_dir)
        segment_paths = []
        for i in range(len(offsets)):
            segment_path = tmp_dir_path / f'segment-{i}.webm'
            _copy_range(path, segment_path, bounds[i], bounds[i + 1])
            segment_paths.append(segment_path)

        # Juda qisqa/bo'sh sessiya (ulab, darhol to'xtatilgan: treksiz yoki kadrsiz fayl) `mkvmerge` ni buzmasin:
        # o'qib bo'lmaydigan bo'lak tashlanadi, uning vaqti keyingi tanaffusga qo'shilib to'ldiriladi.
        keep = [i for i, segment in enumerate(segment_paths) if _stream_info(segment, kind or 'video') is not None]
        if not keep:
            _warn(warnings, f"{path.name}: birorta ham o'qiladigan sessiya yo'q", level='error')
            return path
        if len(keep) < len(segment_paths):
            logging.getLogger('apps').warning('%s: %d ta bo\'sh sessiya tashlandi', path.name, len(segment_paths) - len(keep))
            # Bir lahzalik sessiyadan faqat sarlavha qoladi; katta bo'lak o'qilmasa, ichida dars qismi bor
            lost = [i for i, segment in enumerate(segment_paths) if i not in keep and _file_size(segment) >= DROPPED_SESSION_MIN_BYTES]
            if lost:
                _warn(warnings, f"{path.name}: {len(lost)} ta sessiya o'qilmadi va yakuniy faylga kirmadi ({kind})", level='error')
        used = [segment_paths[i] for i in keep]
        if phone:
            phone_parts = [not _has_ebml_at(segment, 0) for segment in used]
            if kind == 'video' and all(phone_parts):
                joined = path.with_name(f'{path.stem}-normalized.mkv')
                if _join_phone_video(used, [starts[i] for i in keep] if starts else [], joined):
                    return joined
                joined.unlink(missing_ok=True)
                _warn(warnings, f"{path.name}: telefon yozgan {len(used)} ta video fayl ulanmadi", level='error')
                return path
            for pos, is_phone in enumerate(phone_parts):
                converted = tmp_dir_path / f'converted-{pos}.webm'
                if is_phone and _to_webm(used[pos], converted):
                    used[pos] = converted
                elif is_phone:
                    _warn(warnings, f"{path.name}: telefon yozgan bo'lak WebM'ga o'girilmadi ({kind})", level='error')
        if kind == 'video':
            used = _conform_video_segments(used, tmp_dir_path)  # har xil oyna o'lchami / kodek
        if len(used) == 1:
            shutil.copyfile(used[0], normalized_path)
            return normalized_path

        anchor = starts[keep[0]] if starts else None
        fill = bool(kind and from_sessions and anchor)
        parts = [used[0]]
        if fill:
            elapsed = _media_duration(used[0])
            for pos in range(1, len(used)):
                i = keep[pos]
                if elapsed is None:
                    _warn(warnings, f"{path.name}: davomiylik aniqlanmadi, tanaffuslar to'ldirilmadi ({kind})")
                    parts += used[pos:]
                    break
                # Sessiya boshlanish vaqti noma'lum bo'lsa (birinchi bo'lagi yo'qolgan) — tanaffus yo'q deb olinadi;
                # uning farqi keyingi ma'lum boshlanishda to'ldiriladi, shuning uchun umumiy vaqt chizig'i mos qoladi.
                gap = (starts[i] - anchor).total_seconds() - elapsed if starts[i] else 0.0
                if GAP_MIN_SECONDS <= gap <= GAP_MAX_SECONDS:
                    filler = tmp_dir_path / f'gap-{i}.webm'
                    if _make_filler(kind, gap, used[pos - 1], filler):
                        parts.append(filler)
                        elapsed += gap
                        logging.getLogger('apps').info('%s: %.1f s tanaffus to\'ldirildi (%s, sessiya %d)',
                                                       path.name, gap, kind, i)
                    else:
                        _warn(warnings, f"{path.name}: tanaffusni to'ldirib bo'lmadi ({kind}, sessiya {i})")
                duration = _media_duration(used[pos])
                elapsed = None if duration is None else elapsed + duration
                parts.append(used[pos])
        else:
            parts += used[1:]
        ok = _mkv_append(parts, normalized_path)
        if not ok and len(parts) > len(used):
            # To'ldiruvchi bilan ulanmadi (kodek parametrlari mos kelmadi): avvalgidek tanaffussiz, lekin ulaymiz —
            # yozuv butunlay yo'qolmasin
            _warn(warnings, f"{path.name}: to'ldiruvchi bilan ulanmadi, tanaffussiz ulanmoqda")
            normalized_path.unlink(missing_ok=True)
            ok = _mkv_append(used, normalized_path)

    if not ok:
        _warn(warnings, f'{path.name}: {len(offsets)} ta segment ulanmadi, yozuvning bir qismi yakuniy faylda bo\'lmasligi mumkin',
              level='error')
        normalized_path.unlink(missing_ok=True)
        return path
    return normalized_path


def _pad_tail(path, kind: str, seconds: float, warnings=None):
    """Fayl oxiriga `seconds` soniyalik to'ldiruvchi (oxirgi kadr yoki jimlik) ulaydi; yangi fayl yo'lini qaytaradi
    (bajarilmasa — o'zgarishsiz `path`)."""
    import tempfile
    from pathlib import Path

    output = path.with_name(f'{path.stem}-padded{path.suffix}')
    with tempfile.TemporaryDirectory(dir=settings.RECORDINGS_DIR) as tmp:
        filler = Path(tmp) / 'tail.webm'
        if not _make_filler(kind, seconds, path, filler) or not _mkv_append([path, filler], output):
            _warn(warnings, f"{path.name}: oxirini to'ldirib bo'lmadi ({kind}, {seconds:.1f} s), dars oxiri kesilishi mumkin")
            output.unlink(missing_ok=True)
            return path
    return output


def _equalize_ends(video_path, audio_path, recording, created: list, warnings=None):
    """Video va ovoz fayllarining OXIRI ham real soatga mos bo'lsin: biri ikkinchisidan qisqa bo'lsa (masalan o'qituvchi
    brauzerning "Ulashishni to'xtatish" tugmasini bosgan, dars esa davom etgan), qisqasining oxiriga oxirgi kadr/jimlik
    ulanadi. Aks holda `-shortest` darsning oxirgi qismini (ovozni!) kesib tashlardi. `created` — vaqtinchalik fayllar."""
    if not (recording.video_started_at and recording.audio_started_at):
        return video_path, audio_path
    video_duration, audio_duration = _media_duration(video_path), _media_duration(audio_path)
    if video_duration is None or audio_duration is None:
        _warn(warnings, f"{video_path.name}: davomiylik aniqlanmadi, video va ovoz oxiri tenglashtirilmadi")
        return video_path, audio_path
    video_end = recording.video_started_at.timestamp() + video_duration
    audio_end = recording.audio_started_at.timestamp() + audio_duration
    end = max(video_end, audio_end)
    for label, current, missing in (('video', video_path, end - video_end), ('audio', audio_path, end - audio_end)):
        if TAIL_MIN_SECONDS <= missing <= GAP_MAX_SECONDS:
            padded = _pad_tail(current, label, missing, warnings)
            if padded != current:
                created.append(padded)
                if label == 'video':
                    video_path = padded
                else:
                    audio_path = padded
    return video_path, audio_path


def _merge_recording(recording_pk) -> None:
    """Video+audio fayllarini vaqt farqiga moslab (`-itsoffset`) bitta WebM faylga birlashtiradi. Ikkalasi ham
    qayta kodlanmaydi (`-c copy`) — brauzer kamerasi VP8/VP9, mikrofon-mix esa Opus kodlaydi, ikkalasi ham WebM
    konteynerida TABIIY qo'llab-quvvatlanadi (production'da topilgan xato: MP4 konteynerga VP8'ni yozib bo'lmaydi —
    "codec not currently supported in container", chiqish fayli umuman yaratilmagan edi).

    Har ikkala kirish avval `_normalize_webm` orqali o'tkaziladi — ko'p-segmentli (qayta ulangan sessiya) fayllarni
    to'g'rilaydi va oradagi tanaffusni to'ldiradi; keyin `_equalize_ends` ikkalasining oxirini tenglashtiradi.

    `-fflags +genpts` qo'shimcha himoya — kichik, segment ichidagi vaqt tebranishlarini silliqlaydi.
    `-cues_to_front 1` chiqish faylini boshidanoq qidirish mumkin (seekable) qiladi."""
    import logging
    import subprocess
    import uuid as _uuid

    from django.db import transaction

    from apps.lessons.models import LessonRecording

    normalized_paths, warnings = [], []
    try:
        # Oldingi urinish izi tozalanadi (xom fayllar boshidan o'qiladi); shu paytdan keyin yoziladigan kech bo'lak
        # ogohlantirishi pastda saqlab qolinadi
        LessonRecording.objects.filter(pk=recording_pk).update(merge_warning='')
        recording = LessonRecording.objects.select_related('lesson').get(pk=recording_pk)
        raw_video_path = settings.RECORDINGS_DIR / recording.video_file_name
        raw_audio_path = settings.RECORDINGS_DIR / recording.audio_file_name
        video_path = _normalize_webm(raw_video_path, recording.video_sessions, 'video', warnings)
        audio_path = _normalize_webm(raw_audio_path, recording.audio_sessions, 'audio', warnings)
        if video_path != raw_video_path:
            normalized_paths.append(video_path)
        if audio_path != raw_audio_path:
            normalized_paths.append(audio_path)
        # Telefon videosi (H.264/HEVC) WebM'ga sig'maydi: MKV ga nusxalanadi va oxiri kesilmaydi (`-shortest` siz), shuning uchun
        # oxirini to'ldirish ham shart emas. MP4 nusxani odatdagidek `transcode` tayyorlaydi
        webm = (_stream_info(video_path, 'video') or {}).get('codec_name') not in ('h264', 'hevc')
        if webm:
            video_path, audio_path = _equalize_ends(video_path, audio_path, recording, normalized_paths, warnings)
        # .webm, .mp4 EMAS — brauzer kamerasi VP8 (yoki VP9) kodlaydi, va VP8/VP9 MP4 konteynerida UMUMAN
        # qo'llab-quvvatlanmaydi (production'da topilgan xato: "Could not find tag for codec vp8 in stream").
        output_name = f'{recording.lesson.room_name}-{_uuid.uuid4().hex[:6]}-final.{"webm" if webm else "mkv"}'
        output_path = settings.RECORDINGS_DIR / output_name

        if recording.video_started_at and recording.audio_started_at:
            delta = (recording.video_started_at - recording.audio_started_at).total_seconds()
        else:
            delta = 0.0
        video_offset = max(delta, 0.0)
        audio_offset = max(-delta, 0.0)

        cmd = [
            'ffmpeg', '-y',
            '-itsoffset', f'{video_offset:.3f}', '-fflags', '+genpts', '-i', str(video_path),
            '-itsoffset', f'{audio_offset:.3f}', '-fflags', '+genpts', '-i', str(audio_path),
            '-map', '0:v:0', '-map', '1:a:0',
            '-c:v', 'copy', '-c:a', 'copy',
            '-cues_to_front', '1',
            *(['-shortest'] if webm else []), str(output_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0 or not output_path.exists():
            LessonRecording.objects.filter(pk=recording_pk).update(
                status=LessonRecording.Status.FAILED,
                error=f'Birlashtirish xatosi: {result.stderr[-500:]}',
            )
            return
        with transaction.atomic():  # qator qulfi: `_append_chunk` bilan bir vaqtda yozib, ogohlantirishni o'chirib yubormaslik
            late = LessonRecording.objects.select_for_update().values_list('merge_warning', flat=True).get(pk=recording_pk)
            LessonRecording.objects.filter(pk=recording_pk).update(
                file_name=output_name, status=LessonRecording.Status.COMPLETED,
                merge_warning=_joined([*([late] if late else []), *warnings]),
            )
        recording.refresh_from_db()
        recording_became_ready(recording)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger('apps').exception('recording merge failed: %s', exc)
        LessonRecording.objects.filter(pk=recording_pk).update(
            status=LessonRecording.Status.FAILED, error=str(exc)[:500],
        )
    finally:
        for normalized_path in normalized_paths:
            normalized_path.unlink(missing_ok=True)
        # DB ulanishini bu yerda yopmaymiz: `_merge_recording` joriy thread/tranzaksiyada ham chaqiriladi (tiklash buyrug'i, testlar);
        # pool thread'ida uni `_run_merge_in_pool` tozalaydi


def recording_became_ready(recording) -> None:
    """Yozuv fayli tayyor bo'ldi. Yangi yozuvlar MP4 nusxa (iOS) tayyor bo'lgunicha HECH KIMGA ochilmaydi va guruhga e'lon
    qilinmaydi (2026-11-10): konvertatsiya (`apps.lessons.transcode`) tugagach e'lon qilinadi. Allaqachon MP4 bo'lsa — darhol."""
    from apps.lessons import transcode
    from apps.lessons.models import LessonRecording as Recording

    if transcode.needs_mp4(recording):
        Recording.objects.filter(pk=recording.pk).update(convert_required=True)
        return
    _announce_recording_ready(recording)


def _announce_recording_ready(recording) -> None:
    """Yozuv (video+audio birlashgan, yoki faqat bittasi) tayyor bo'lganda
    guruh chatga e'lon qiladi. Bu — endi `finish_lesson` ichida EMAS,
    chunki brauzer video/audio yuklashni finish tugmasi bosilgandan KEYIN
    ham davom ettirishi mumkin (chunked upload asinxron); e'lon faqat
    fayl HAQIQATAN tayyor bo'lganda yuboriladi.

    O'qituvchi darsni tugatishda "guruhga yuborish"ni o'chirgan bo'lsa (`post_to_chat=False`) e'lon ham, bildirishnoma ham
    yuborilmaydi; e'lon bir martadan (`announced_at`). E'lon yiqilsa belgi qaytariladi (tranzaksiya) va
    `announce_failed_at` qo'yiladi — `retry_failed_announcements` qayta urinadi."""
    import logging

    from django.db import transaction

    from apps.lessons.models import LessonRecording as Recording

    try:
        if not recording.post_to_chat:
            return
        with transaction.atomic():
            claimed = Recording.objects.filter(pk=recording.pk, announced_at__isnull=True).update(
                announced_at=timezone.now(), announce_failed_at=None,
            )
            if not claimed:
                return
            from apps.lessons.services import publish_recording_message
            title = recording.title or recording.lesson.title or recording.lesson.course.title
            publish_recording_message(recording.lesson, title)
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').exception('recording announce failed')
        Recording.objects.filter(pk=recording.pk, announced_at__isnull=True, announce_failed_at__isnull=True).update(
            announce_failed_at=timezone.now(),
        )


ANNOUNCE_RETRY_FOR = timedelta(hours=24)


def retry_failed_announcements(*, now=None) -> int:
    """E'loni yiqilgan yozuvlarni qayta e'lon qiladi (`recover_recordings` buyrug'idan). Birinchi xatodan 24 soat o'tsa
    urinish to'xtatiladi: belgi saqlanadi va `check_failed_recordings` adminlarga xabar qiladi.
    Qaytaradi: muvaffaqiyatli e'lonlar soni."""
    from apps.lessons.models import LessonRecording

    now = now or timezone.now()
    pending = LessonRecording.objects.select_related('lesson__course').filter(
        announce_failed_at__gte=now - ANNOUNCE_RETRY_FOR, announced_at__isnull=True, post_to_chat=True,
        status=LessonRecording.Status.COMPLETED,
    )
    done = 0
    for recording in pending:
        _announce_recording_ready(recording)
        done += LessonRecording.objects.filter(pk=recording.pk, announced_at__isnull=False).count()
    return done
