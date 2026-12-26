"""Bildirishnoma service layer — admin xabar yuborishi, o'qildi belgilash."""
import json
import logging
import re
import threading

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.core import audit, background

from . import realtime
from .models import Notification, NotificationRecipient, PushDevice, PushSubscription
from .push_safety import NoRedirectSession, is_public_endpoint

logger = logging.getLogger('apps')
_firebase_app = None
_firebase_unavailable = False
_firebase_lock = threading.Lock()
WEBPUSH_TIMEOUT = 10  # soniya

# Rich editor (CKEditor) HTML'iga ruxsat etilgan teglar — XSS'dan himoya.
# Rasm/fayl yo'q (FRD: hozircha faqat formatlangan matn) — shuning uchun
# img/src kabi tashqi resurs teglariga ruxsat berilmaydi.
_ALLOWED_TAGS = {
    'p', 'br', 'b', 'strong', 'i', 'em', 'u', 's', 'strike',
    'h2', 'h3', 'ul', 'ol', 'li', 'blockquote', 'a',
}
_ALLOWED_ATTRS = {'a': {'href'}}


def sanitize_html(html: str) -> str:
    """Admin yozgan HTML'ni tozalaydi. nh3 (Rust ammonia) bo'lsa u bilan,
    bo'lmasa konservativ regex fallback (homework/services.py bilan bir xil yondashuv)."""
    html = (html or '').strip()
    if not html:
        return ''
    try:
        import nh3
        return nh3.clean(html, tags=_ALLOWED_TAGS, attributes=_ALLOWED_ATTRS)
    except ImportError:
        return re.sub(r'<[^>]+>', '', html)


def strip_html(html: str) -> str:
    """Mobil push bannerida teglar tozalanmaydi (oddiy matn banner) — shuning
    uchun `description`dagi (allaqachon `sanitize_html`dan o'tgan, cheklangan
    teglar bilan) HTML'ni to'liq matnga aylantiramiz."""
    html = (html or '').strip()
    if not html:
        return ''
    try:
        import nh3
        return nh3.clean(html, tags=set()).strip()
    except ImportError:
        return re.sub(r'<[^>]+>', ' ', html).strip()


def _display_name(user: User) -> str:
    return (user.get_full_name() or '').strip() or user.username


def language_of(user: User) -> str:
    return user.preferred_language or settings.LANGUAGE_CODE


def text_for(notification: Notification, lang: str) -> str:
    """Xabar matni shu tilda; tarjimasi saqlanmagan bo'lsa (qo'lda yozilgan matn) asl ko'rinishida."""
    return ((notification.data or {}).get('i18n') or {}).get(lang) or notification.description


def _by_language(users) -> dict:
    groups = {}
    for user in users:
        groups.setdefault(language_of(user), []).append(user)
    return groups


def _render(description, lang: str) -> str:
    """`description` matn, `gettext_lazy` yoki funksiya: tizim xabari har tilda qaytadan yasaladi."""
    with translation.override(lang):
        return sanitize_html(str(description() if callable(description) else description))


def announce_title(notification: Notification) -> str:
    """O'qituvchi o'zi yozgan xabar uchun sarlavha: "O'qituvchi ismi · Guruh nomi" (guruhsiz bo'lsa faqat ism). Tizim xabarlari
    (`kind` bor) va ma'lumotsiz xabarlar uchun bo'sh qaytadi — odatiy sarlavha ishlatiladi."""
    data = notification.data or {}
    if (notification.kind.startswith('support_') or notification.kind == 'admin_announcement') and data.get('title'):
        return str(data['title'])  # «Murojaat #1042 ga javob keldi» / admin e'lonining o'z sarlavhasi
    if notification.kind:
        return ''
    teacher = (data.get('teacher_name') or '').strip()
    group = (data.get('course_title') or '').strip()
    return f'{teacher} · {group}' if teacher and group else teacher


PUSH_DEFAULT_TITLE = 'YolUp'


def push_title(notification: Notification) -> str:
    """Push sarlavhasi: o'qituvchi xabarida "Ism · Guruh", tizim xabarida tur sarlavhasi (ro'yxatdagi bilan bir xil, masalan "Dars yozuvi tayyor"),
    boshqasida "YolUp". Oldin hamma tizim xabari "Fokus" (eski nom) bilan chiqardi."""
    from .serializers import title_of

    return announce_title(notification) or title_of(notification.kind, notification.link_type) or PUSH_DEFAULT_TITLE


# Faqat ilova ichida ko'rinadigan turlar: push (brauzer/telefon) va email ketmaydi
# 'homework_submitted': AI tekshirayotganda ochiq ekran yangilansin; push baholash kerak bo'lganda bir marta ('homework_pending_review')
IN_APP_ONLY_KINDS = frozenset({'lesson.finished', 'homework_submitted'})
NO_EMAIL_KINDS = frozenset({'lesson.ending_soon'})  # daqiqalar ichida eskiradigan so'rov: faqat ilova va push
BROADCAST_INLINE_LIMIT = 50  # shundan ko'p oluvchiga WS tarqatish fonda


@transaction.atomic
def send_notification(
    *, sender: User, description, target_type: str, user_id=None, request=None,
    link_type: str = '', link_id: str = '', kind: str = '', user_ids=None, data=None,
    course_id=None, include_parents: bool = False,
) -> Notification:
    if target_type not in Notification.Target.values:
        raise ValidationError({'target_type': _("'user', 'users', 'parents_of', 'course' yoki 'all' bo'lishi kerak.")})
    clean = _render(description, settings.LANGUAGE_CODE)
    if not clean:
        raise ValidationError({'description': _("Xabar matni bo'sh bo'lishi mumkin emas.")})

    if target_type == Notification.Target.USER:
        try:
            recipients = [User.objects.get(pk=user_id)]
        except (User.DoesNotExist, ValueError, TypeError):
            raise NotFound(_('Foydalanuvchi topilmadi.'))
    elif target_type in (Notification.Target.USERS, Notification.Target.PARENTS_OF):
        recipients = _resolve_group(target_type, user_ids)
    elif target_type == Notification.Target.COURSE:
        recipients = _resolve_course(course_id, include_parents)
    else:
        recipients = list(User.objects.filter(is_active=True).exclude(pk=sender.pk))  # nofaol hisoblarga ham ketardi

    if kind:  # foydalanuvchi o'chirib qo'ygan turdagi xabar unga yaratilmaydi (auth/me `muted_kinds`)
        recipients = [u for u in recipients if kind not in (u.muted_kinds or [])]

    data = dict(data or {})
    data.pop('i18n', None)
    if not isinstance(description, str):  # tizim matni: har qabul qiluvchi o'z tilida o'qiydi
        translated = {lang: _render(description, lang) for lang in _by_language(recipients) if lang != settings.LANGUAGE_CODE}
        if translated:
            data['i18n'] = translated
    if not kind and sender.role == User.Role.TEACHER:
        # O'qituvchi yozgan xabar: kim va qaysi guruhdan ekani ko'rinsin (push va ro'yxat sarlavhasi)
        data.setdefault('teacher_name', _display_name(sender))
        if target_type == Notification.Target.COURSE and course_id:
            from apps.lessons.models import Course

            course = Course.objects.filter(pk=course_id).only('id', 'title').first()
            if course is not None:
                data.setdefault('course_id', str(course.id))
                data.setdefault('course_title', course.title)
    notification = Notification.objects.create(
        sender=sender, description=clean, target_type=target_type,
        link_type=link_type, link_id=link_id, kind=kind, data=data,
    )
    NotificationRecipient.objects.bulk_create([
        NotificationRecipient(notification=notification, user=u) for u in recipients
    ])

    if len(recipients) > BROADCAST_INLINE_LIMIT:  # ko'p oluvchi: WS tarqatish so'rovni ushlab turmasin (2026-12-06 audit)
        transaction.on_commit(lambda: background.run(realtime.broadcast_notification, notification, recipients))
    else:
        transaction.on_commit(lambda: realtime.broadcast_notification(notification, recipients))
    # Push tashqi xizmatlarga (brauzer/FCM) har qurilmaga alohida so'rov yuboradi: so'rov ichida emas, fonda (sekin qurilma xabar yuborishni to'xtatmasin)
    if kind not in IN_APP_ONLY_KINDS:
        transaction.on_commit(lambda: background.run(send_web_push, notification, recipients))
        transaction.on_commit(lambda: background.run(send_mobile_push, notification, recipients))
        if kind not in NO_EMAIL_KINDS:
            transaction.on_commit(lambda: send_email_notification(notification, recipients))
    audit.record(
        action='notification.send', actor=sender, target=notification,
        meta={'target_type': target_type, 'recipient_count': len(recipients)}, request=request,
    )
    return notification


def send_event(
    *, sender: User, recipients, description, kind: str, data=None, link_type: str = '', link_id: str = '', request=None,
):
    """Tizim hodisasi (davomat, xavfsizlik, bog'lanish, rozilik) — berilgan foydalanuvchilarga. Turini o'chirib qo'ygan
    foydalanuvchilarga yuborilmaydi; hech kim qolmasa xabar yaratilmaydi (`None`). Xato asosiy amalni to'xtatmasin deb
    chaqiruvchi `try/except` ichida ishlatadi."""
    users = [u for u in dict.fromkeys(recipients) if kind not in (u.muted_kinds or [])]
    if not users:
        return None
    return send_notification(
        sender=sender, description=description, target_type=Notification.Target.USERS, user_ids=[u.id for u in users],
        kind=kind, data=data or {}, link_type=link_type, link_id=link_id, request=request,
    )


def delete_for_user(*, user: User, notification_id) -> None:
    """Bildirishnomani FAQAT shu foydalanuvchining inbox'idan o'chiradi (boshqa qabul qiluvchilarniki qoladi)."""
    deleted, _details = NotificationRecipient.objects.filter(notification_id=notification_id, user=user).delete()
    if not deleted:
        raise NotFound(_('Bildirishnoma topilmadi.'))


def mark_unread(*, user: User, ids) -> int:
    """"O'qilgan" belgisini bekor qiladi (masalan "Barchasi o'qildi · Bekor qilish"). Qaytaradi: nechtasi o'zgardi."""
    return NotificationRecipient.objects.filter(user=user, notification_id__in=ids or []).update(read_at=None)


def _resolve_group(target_type: str, user_ids) -> list:
    """`users` — berilgan foydalanuvchilar; `parents_of` — berilgan o'quvchilarning tasdiqlangan ota-onalari."""
    from apps.accounts.models import ParentChildLink

    ids = list(dict.fromkeys(user_ids or []))
    if not ids:
        raise ValidationError({'user_ids': _("Foydalanuvchilar ro'yxati kerak.")})
    if target_type == Notification.Target.USERS:
        return list(User.objects.filter(pk__in=ids, is_active=True))
    parent_ids = ParentChildLink.objects.filter(
        student_id__in=ids, status=ParentChildLink.Status.APPROVED,
    ).values('parent_id')
    return list(User.objects.filter(pk__in=parent_ids, is_active=True))


def _resolve_course(course_id, include_parents: bool) -> list:
    """Guruhning barcha tasdiqlangan o'quvchilari (+ ixtiyoriy: ularning tasdiqlangan ota-onalari)."""
    from apps.accounts.models import ParentChildLink
    from apps.lessons.models import Course, Enrollment

    try:
        course = Course.objects.get(pk=course_id)
    except (Course.DoesNotExist, ValueError, TypeError, DjangoValidationError):
        raise NotFound(_('Guruh topilmadi.'))
    student_ids = list(
        Enrollment.objects.filter(course=course, status=Enrollment.Status.APPROVED).values_list('student_id', flat=True)
    )
    ids = set(student_ids)
    if include_parents and student_ids:
        ids |= set(ParentChildLink.objects.filter(
            student_id__in=student_ids, status=ParentChildLink.Status.APPROVED,
        ).values_list('parent_id', flat=True))
    return list(User.objects.filter(pk__in=ids, is_active=True))


def authorize_teacher_targets(*, teacher: User, target_type: str, user_ids, course_id=None) -> None:
    """O'qituvchi (umumiy `notification.send` huquqisiz) faqat O'Z o'quvchilariga yoki ularning ota-onalariga yubora oladi:
    `user_ids` — uning kurslaridagi tasdiqlangan o'quvchilar bo'lishi shart."""
    from apps.lessons.models import Course, Enrollment

    if target_type == Notification.Target.COURSE:
        if not Course.objects.filter(pk=course_id, teacher=teacher).exists():
            raise PermissionDenied(_("Bu guruh sizniki emas."))
        return
    if target_type not in (Notification.Target.USERS, Notification.Target.PARENTS_OF):
        raise PermissionDenied(_("O'qituvchi faqat o'z o'quvchilari yoki ularning ota-onalariga yubora oladi."))
    ids = set(user_ids or [])
    own = set(
        Enrollment.objects.filter(course__teacher=teacher, status=Enrollment.Status.APPROVED, student_id__in=ids)
        .values_list('student_id', flat=True)
    )
    if not ids or ids - own:
        raise PermissionDenied(_("Ro'yxatda sizning o'quvchingiz bo'lmagan foydalanuvchi bor."))


MAX_EMAILS = 200


def send_email_notification(notification: Notification, recipients: list[User]) -> None:
    """"Email xabarnomalar" yoqilgan (`notify_email`) va email manzili bor qabul qiluvchilarga xat. Email ulanmagan bo'lsa
    jim o'tkaziladi; yuborish alohida oqimda, xato bildirishnomaga ta'sir qilmaydi."""
    from apps.core import background, mailer

    if not mailer.configured():
        return
    # Tasdiqlanmagan manzil begona odamniki bo'lishi mumkin (`email_exempt` — tekshiruvdan ozod qilingan eski hisob)
    eligible = [u for u in recipients if u.notify_email and u.email and (u.email_verified or u.email_exempt)]
    emails = [u.email for u in eligible]
    if len(emails) > MAX_EMAILS:
        logger.warning('notification %s: email faqat %d tadan %d tasiga yuboriladi', notification.pk, len(emails), MAX_EMAILS)
        eligible = eligible[:MAX_EMAILS]
    for lang, users in _by_language(eligible).items():
        with translation.override(lang):
            subject = str(_('YolUp: yangi bildirishnoma'))
            footer = str(_("Bu xatlarni profil sozlamalarida o'chirib qo'yishingiz mumkin."))
        background.run(_send_emails, [u.email for u in users], strip_html(text_for(notification, lang)), subject, footer)


def _send_emails(emails: list, text: str, subject: str, footer: str) -> None:
    from apps.core import mailer

    body = f'{text}\n\n— YolUp\n{footer}'
    for address in emails:
        try:
            mailer.send_email(address, subject, body)
        except Exception:  # noqa: BLE001 — bitta manzil xatosi qolganlarga xalaqit bermasin
            logger.warning('Bildirishnoma xati yuborilmadi: %s', address)


def mark_read(*, user: User, notification_id) -> NotificationRecipient:
    try:
        recipient = NotificationRecipient.objects.get(notification_id=notification_id, user=user)
    except (NotificationRecipient.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Bildirishnoma topilmadi.'))
    if recipient.read_at is None:
        recipient.read_at = timezone.now()
        recipient.save(update_fields=['read_at'])
    return recipient


def mark_all_read(*, user: User) -> int:
    """Foydalanuvchining hamma o'qilmagan bildirishnomasini o'qilgan deb belgilaydi. Qaytaradi: nechtasi."""
    return NotificationRecipient.objects.filter(user=user, read_at__isnull=True).update(read_at=timezone.now())


# ── Web Push — ilova/tab yopiq bo'lganda ham bildirishnoma ─────────────────

def save_push_subscription(*, user: User, endpoint: str, p256dh: str, auth: str) -> PushSubscription:
    """Brauzer `PushManager.subscribe()` natijasini saqlaydi. `endpoint`
    UNIQUE — bitta brauzer nusxasi qayta obuna bo'lsa, eski qatorning o'zi
    yangilanadi (boshqa foydalanuvchiga o'tib ketmasin — masalan umumiy
    kompyuterda chiqib, boshqa hisobga kirilsa)."""
    sub, _created = PushSubscription.objects.update_or_create(
        endpoint=endpoint, defaults={'user': user, 'p256dh': p256dh, 'auth': auth},
    )
    return sub


def remove_push_subscription(*, user: User, endpoint: str) -> bool:
    deleted, _details = PushSubscription.objects.filter(user=user, endpoint=endpoint).delete()
    return bool(deleted)


def _vapid_key():
    """`pywebpush` satrni base64 (yoki fayl yo'li) deb o'qiydi: PEM matni berilsa har bir push "Could not deserialize
    key data" bilan yiqiladi. `.env` da PEM bitta qatorda `\\n` bilan yozilgan bo'lishi ham mumkin."""
    key = settings.VAPID_PRIVATE_KEY.strip().replace('\\n', '\n')
    if not key.startswith('-----BEGIN'):
        return key
    from py_vapid import Vapid

    return Vapid.from_pem(key.encode())


def send_web_push(notification: Notification, recipients: list[User], title: str = '') -> None:
    """Har qabul qiluvchining barcha obuna qilingan qurilmalariga push
    yuboradi — ilova/tab yopiq bo'lsa ham operatsion tizim darajasida
    bildirishnoma chiqishi uchun. Best-effort: bitta obuna muvaffaqiyatsiz
    bo'lsa ham (masalan brauzer obunani bekor qilgan — 404/410), boshqalarga
    ta'sir qilmaydi; eskirgan obuna avtomatik o'chiriladi."""
    from pywebpush import WebPushException, webpush

    user_ids = [u.id for u in recipients]
    subs = PushSubscription.objects.filter(user_id__in=user_ids)
    if not subs:
        return
    session = NoRedirectSession()
    languages = {u.id: language_of(u) for u in recipients}
    payloads = {}
    for lang in set(languages.values()):
        with translation.override(lang):
            payloads[lang] = json.dumps({
                'title': title or push_title(notification),
                # OS bannerida HTML teglar ko'rinmasin (mobil push bilan bir xil)
                'body': strip_html(text_for(notification, lang))[:200],
                'kind': notification.kind,
                'link_type': notification.link_type,
                'link_id': notification.link_id,
            })
    for sub in subs:
        if not is_public_endpoint(sub.endpoint, resolve=True):
            logger.warning('web push: ochiq bo\'lmagan manzil o\'tkazib yuborildi (user %s)', sub.user_id)
            if not is_public_endpoint(sub.endpoint):  # manzilning o'zi yaroqsiz — qayta urinishdan foyda yo'q
                sub.delete()
            continue
        try:
            webpush(
                subscription_info={
                    'endpoint': sub.endpoint,
                    'keys': {'p256dh': sub.p256dh, 'auth': sub.auth},
                },
                data=payloads[languages[sub.user_id]],
                vapid_private_key=_vapid_key(),
                vapid_claims={'sub': settings.VAPID_CLAIM_EMAIL},
                timeout=WEBPUSH_TIMEOUT,  # busiz javob bermagan push serveri fon oqimini cheksiz band qiladi
                requests_session=session,
            )
        except WebPushException as exc:
            status_code = getattr(exc.response, 'status_code', None)
            if status_code in (404, 410):
                # Brauzer obunani bekor qilgan (masalan foydalanuvchi ruxsatni
                # olib tashlagan) — eskirgan qatorni o'chirib qo'yamiz.
                sub.delete()
            else:
                logger.warning('web push failed (%s): %s', status_code, exc)
        except Exception:  # noqa: BLE001 — push umuman ishlamasa ham notification o'zi saqlanib qolgan
            logger.exception('web push failed')


# ── Mobil push (FCM) — PUSH-BACKEND.md ──────────────────────────────────────

def register_push_device(
    *, user: User, token: str, platform: str, device_id: str, app_version: str = '', session_id=None,
) -> PushDevice:
    """Mobil ilova HAR OCHILGANDA token yuboradi (FCM tavsiyasi) — shuning
    uchun `update_or_create`, takroriy so'rov xato emas, normal holat.
    Kalit `(user, device_id)`: token o'zgaruvchan, device_id barqaror."""
    device, _created = PushDevice.objects.update_or_create(
        user=user, device_id=device_id,
        defaults={'token': token, 'platform': platform, 'app_version': app_version, 'session_id': _own_session(user, session_id)},
    )
    return device


def _own_session(user: User, session_id):
    from apps.accounts.models import UserSession

    if not session_id:
        return None
    return UserSession.objects.filter(pk=session_id, user=user, revoked_at__isnull=True).values_list('pk', flat=True).first()


def remove_push_device(*, user: User, device_id: str) -> bool:
    deleted, _details = PushDevice.objects.filter(user=user, device_id=device_id).delete()
    return bool(deleted)


def _firebase_messaging():
    """Firebase Admin SDK'ni bir marta ishga tushiradi. `GOOGLE_APPLICATION_CREDENTIALS`
    sozlanmagan yoki fayl topilmasa — mobil push jim o'chiriladi (best-effort,
    Web Push'ga ta'sir qilmaydi; xuddi shunday VAPID kalitlari uchun ham amal
    qiladi)."""
    # Fon oqimlari bir vaqtda birinchi push yuborsa, ikkinchi `initialize_app` "app allaqachon bor" deb yiqilib,
    # `_firebase_unavailable` ni qo'ygan va mobil push jarayon oxirigacha o'chib qolgan bo'lardi
    with _firebase_lock:
        return _init_firebase_messaging()


def _init_firebase_messaging():
    """`_firebase_lock` ostida chaqiriladi."""
    global _firebase_app, _firebase_unavailable
    if _firebase_unavailable:
        return None
    if _firebase_app is not None:
        from firebase_admin import messaging
        return messaging

    import os

    cred_path = getattr(settings, 'GOOGLE_APPLICATION_CREDENTIALS', '') or os.getenv(
        'GOOGLE_APPLICATION_CREDENTIALS', '',
    )
    if not cred_path or not os.path.isfile(cred_path):
        _firebase_unavailable = True
        logger.info('mobile push: GOOGLE_APPLICATION_CREDENTIALS sozlanmagan — o\'chirilgan')
        return None
    try:
        import firebase_admin
        from firebase_admin import credentials, messaging

        _firebase_app = firebase_admin.initialize_app(credentials.Certificate(cred_path))
        return messaging
    except ImportError:
        _firebase_unavailable = True
        logger.warning('mobile push: firebase-admin o\'rnatilmagan')
        return None
    except Exception:  # noqa: BLE001 — noto'g'ri JSON va h.k. — mobil push jim o'chadi
        _firebase_unavailable = True
        logger.exception('mobile push: Firebase ishga tushmadi')
        return None


def send_mobile_push(notification: Notification, recipients: list[User], title: str = '', tag: str = '') -> None:
    """`send_web_push` bilan bir xil naqsh (best-effort, eskirgan qurilma
    o'chiriladi), faqat FCM orqali mobil qurilmalarga. `tag` bir xil bo'lsa telefon eskisini yangisi bilan almashtiradi."""
    user_ids = [u.id for u in recipients]
    devices = list(PushDevice.objects.filter(user_id__in=user_ids))
    if not devices:
        return
    messaging = _firebase_messaging()
    if messaging is None:
        return

    from firebase_admin.exceptions import FirebaseError

    languages = {u.id: language_of(u) for u in recipients}
    texts = {}
    for lang in set(languages.values()):
        with translation.override(lang):
            texts[lang] = (title or push_title(notification), strip_html(text_for(notification, lang))[:200])
    for device in devices:
        device_title, body = texts[languages[device.user_id]]
        message = messaging.Message(
            token=device.token,
            notification=messaging.Notification(title=device_title, body=body),
            data={
                'notification_id': str(notification.id),
                'link_type': notification.link_type or '',
                'link_id': notification.link_id or '',
                'kind': notification.kind or '',
            },
            android=messaging.AndroidConfig(
                priority='high', notification=messaging.AndroidNotification(tag=tag) if tag else None,
            ),
            apns=messaging.APNSConfig(
                payload=messaging.APNSPayload(aps=messaging.Aps(sound='default', thread_id=tag or None)),
            ),
        )
        try:
            messaging.send(message)
            logger.info('mobile push yuborildi: user=%s qurilma=%s kind=%s', device.user_id, device.id, notification.kind)
        except messaging.UnregisteredError:
            device.delete()
        except messaging.SenderIdMismatchError:
            device.delete()
        except FirebaseError as exc:
            logger.warning('mobile push failed for device %s: %s', device.id, exc.code)
        except Exception:  # noqa: BLE001 — push umuman ishlamasa ham notification o'zi saqlanib qolgan
            logger.exception('mobile push failed')
