"""Accounts service layer — barcha yozuvchi biznes-logika shu yerda.

Qoida: view'lar faqat HTTP bilan ishlaydi (parse/serialize), qaror va yozuv —
service'da. Har bir muhim harakat audit'ga tushadi.
"""
import secrets
import uuid

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, Throttled, ValidationError

from apps.core import audit, email_check
from apps.core.limits import limited_text
from apps.core.text import clean_text

from .models import Consent, ParentChildLink, SocialIdentity, TeacherCertificate, User

# O'quvchi/ota-ona uchun standart 15 daqiqa (User.lesson_reminder_minutes
# maydon standarti) yetarli — o'qituvchi esa darsni BOSHLASHI kerak,
# shuning uchun biroz kamroq (10 daqiqa) oldindan ogohlantiriladi.
TEACHER_LESSON_REMINDER_MINUTES = 10


def _notify_admins_of_pending_teacher(teacher: User, request=None) -> None:
    """Yangi o'qituvchi ro'yxatdan o'tganda BARCHA adminlarga bildirishnoma.
    (Tasdiqlash endi to'siq emas — o'qituvchi darhol ishlay oladi — lekin
    admin yangi o'qituvchidan xabardor bo'lib turadi. `kind` nomi frontend
    bilan moslik uchun o'zgarmagan.)"""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    full_name = teacher.get_full_name() or teacher.username
    admin_ids = User.objects.filter(
        role__in=[User.Role.ADMIN, User.Role.SUPER_ADMIN],
    ).values_list('id', flat=True)
    for admin_id in admin_ids:
        send_notification(
            sender=teacher,
            description=lambda: _("Yangi o'qituvchi ro'yxatdan o'tdi: %(name)s (@%(username)s).") % {
                'name': full_name, 'username': teacher.username,
            },
            target_type=Notification.Target.USER, user_id=admin_id,
            kind='teacher_pending_approval', link_type='teacher', link_id=str(teacher.id),
            request=request,
        )


def _notify_teacher_approved(teacher: User, request=None) -> None:
    """Tasdiqlangandan keyin o'qituvchining o'ziga xabar — endi kurs/dars
    ochish kabi barcha amallar ochilganini bilishi uchun."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    send_notification(
        sender=teacher,
        description=_("Sizning hisobingiz admin tomonidan tasdiqlandi — endi kurs va dars yaratishingiz mumkin."),
        target_type=Notification.Target.USER, user_id=teacher.id,
        kind='teacher_approved', request=request,
    )


@transaction.atomic
def register_user(
    *, username: str, password: str, role: str, request=None, phone_token: str = '', email_token: str = '',
    require_email: bool = False, **extra,
) -> User:
    if role not in (User.Role.TEACHER, User.Role.PARENT, User.Role.STUDENT):
        raise ValidationError({'role': _("Faqat o'qituvchi, ota-ona yoki o'quvchi ro'yxatdan o'ta oladi.")})
    if require_email and not email_token:
        raise ValidationError({'email_token': _("Email tasdiqlanishi shart: avval emailga kelgan kodni tasdiqlang.")})
    if email_token:
        extra['email'] = _clean_email_input(extra.get('email'))
    email = (extra.get('email') or '').strip()
    proven = bool(email_token) or bool(extra.get('email_verified'))  # kod yoki Google/Apple tasdiqlagan
    if email and not proven:
        email_check.check(email)
    if email and email_taken(email, verified_only=proven):
        raise ValidationError({'email': EMAIL_TAKEN_MESSAGE})
    user = User(username=username, role=role, **extra)
    if phone_token:
        user.phone_verified = consume_phone_token(phone_token, user.phone)
        user.phone_verified_at = timezone.now()
    if email_token:
        user.email_verified = consume_email_token(email_token, user.email)
    if role == User.Role.TEACHER:
        # `is_approved` standart True: yangi o'qituvchi darhol ishlay oladi
        # (loyiha egasi qarori, 2026-10-05). Bayroq saqlanib qolgan — admin
        # uni qo'lda False qilsa, o'qituvchi yana bloklanadi (apps.core.permissions).
        user.lesson_reminder_minutes = TEACHER_LESSON_REMINDER_MINUTES
    user.set_password(password)
    if email and proven:
        release_unverified_email(email)
    user.save()
    audit.record(action='auth.register', actor=user, target=user, meta={'role': role}, request=request)
    if role == User.Role.TEACHER:
        transaction.on_commit(lambda: _notify_admins_of_pending_teacher(user, request=request))
    return user


def _free_username(email: str) -> str:
    """Ijtimoiy akkaunt uchun band bo'lmagan login: email boshi + (kerak bo'lsa) tasodifiy raqamlar."""
    import re
    import secrets

    base = re.sub(r'[^a-zA-Z0-9._]', '', (email or '').split('@')[0])[:20].lower() or 'user'
    if len(base) < 3:
        base = f'user{base}'
    candidate = base
    for _attempt in range(30):
        if not User.objects.filter(username__iexact=candidate).exists():
            return candidate
        candidate = f'{base}{secrets.randbelow(9000) + 1000}'
    return f'{base}{secrets.token_hex(4)}'


def social_login(*, provider: str, id_token: str, role=None, first_name: str = '', last_name: str = '', request=None):
    """Google/Apple bilan kirish. Qaytaradi `(holat, qiymat)`:

    - `('login', user)` — shu provayder akkaunti avval bog'langan yoki TASDIQLANGAN email bo'yicha mavjud akkaunt topildi;
    - `('created', user)` — yangi akkaunt ochildi (`role` berilgan);
    - `('signup_required', claims)` — yangi foydalanuvchi, lekin `role` berilmagan: ilova rol tanlatib qayta yuboradi.

    Xavfsizlik: mavjud akkauntga FAQAT ikkala tomonda email tasdiqlangan bo'lsa bog'lanadi (aks holda birovning emailini
    yozib olib akkauntini egallash mumkin bo'lardi). Parolsiz akkaunt: parol faqat "parolni tiklash" orqali o'rnatiladi."""
    from . import social

    claims = social.verify_id_token(provider, id_token)
    identity = SocialIdentity.objects.select_related('user').filter(provider=provider, subject=claims.subject).first()
    if identity is not None:
        if not identity.user.is_active:
            raise PermissionDenied(_('Akkaunt faol emas.'))
        return 'login', identity.user

    if claims.email and claims.email_verified:
        matches = list(User.objects.filter(email__iexact=claims.email, email_verified=True, is_active=True)[:2])
        if len(matches) == 1:
            SocialIdentity.objects.create(user=matches[0], provider=provider, subject=claims.subject, email=claims.email)
            audit.record(action='auth.social_link', actor=matches[0], target=matches[0], meta={'provider': provider}, request=request)
            return 'login', matches[0]

    if not role:
        return 'signup_required', claims

    with transaction.atomic():
        user = register_user(
            username=_free_username(claims.email), password=secrets.token_urlsafe(32), role=role, request=request,
            first_name=(first_name or claims.first_name)[:150], last_name=(last_name or claims.last_name)[:150],
            email=claims.email, email_verified=bool(claims.email and claims.email_verified),
        )
        user.set_unusable_password()
        user.save(update_fields=['password'])
        SocialIdentity.objects.create(user=user, provider=provider, subject=claims.subject, email=claims.email)
    audit.record(action='auth.social_register', actor=user, target=user, meta={'provider': provider}, request=request)
    return 'created', user


def get_teacher(*, teacher_id) -> User:
    """Admin ko'rinishlarida (statistika/baholar) qayta-qayta kerak bo'lgan
    "topilmasa 404" qidiruvi — `approve_teacher` bilan bir xil xato xabari."""
    try:
        return User.objects.get(pk=teacher_id, role=User.Role.TEACHER)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'qituvchi topilmadi."))


@transaction.atomic
def approve_teacher(*, admin: User, teacher_id, request=None) -> User:
    """Admin tomonidan tasdiqlash — shundan keyin o'qituvchiga hamma narsa ochiladi."""
    teacher = get_teacher(teacher_id=teacher_id)
    if not User.objects.filter(pk=teacher.pk, is_approved=False).update(is_approved=True):
        return teacher  # allaqachon tasdiqlangan: tugma qayta bosilganda xabar takrorlanmaydi
    teacher.is_approved = True
    audit.record(action='teacher.approve', actor=admin, target=teacher, request=request)
    transaction.on_commit(lambda: _notify_teacher_approved(teacher, request=request))
    return teacher


@transaction.atomic
def create_child(*, creator: User, username: str, password: str, request=None, course_id=None, **extra) -> User:
    """O'quvchi hisobini yaratadi — ota-ona yoki o'qituvchi.

    Ota-ona yaratsa — ParentChildLink darhol APPROVED (FRD: auth.child_create).
    O'qituvchi yaratsa — bog'lanish yaratilmaydi (o'qituvchi ota-ona emas);
    o'quvchiga invite_code beriladi, haqiqiy ota-ona keyin shu kod orqali
    bog'lanishi mumkin. O'qituvchi bolani alohida enroll/ orqali kursiga
    biriktiradi.
    """
    course = None
    if course_id:
        # `course_id` faqat o'qituvchi uchun: o'z kursiga darhol biriktiradi (xato bo'lsa hisob ham yaratilmaydi)
        from apps.lessons.models import Course

        if creator.role != User.Role.TEACHER:
            raise ValidationError({'course_id': _("Kursga faqat o'qituvchi biriktira oladi.")})
        course = Course.objects.filter(pk=course_id).first()
        if course is None:
            raise NotFound(_('Kurs topilmadi.'))
        if course.teacher_id != creator.id:
            raise PermissionDenied(_("Faqat o'z kursingizga o'quvchi biriktira olasiz."))
    # Ota-ona yaratgan hisob: bola birinchi kirishda parolni o'zi almashtirishi shart (frontend `must_change_password` ni tekshiradi)
    child = User(
        username=username, role=User.Role.STUDENT, must_change_password=creator.role == User.Role.PARENT, email_exempt=True, **extra,
    )
    child.set_password(password)
    child.save()
    if course is not None:
        from apps.lessons import services as lesson_services

        lesson_services.enroll(course_id=course.id, by_user=creator, student_id=child.id, request=request, trusted=True)
        child.enrolled_course_id = course.id
    if creator.role == User.Role.PARENT:
        ParentChildLink.objects.create(
            parent=creator, student=child, status=ParentChildLink.Status.APPROVED,
            responded_at=timezone.now(),
        )
    audit.record(action='child.create', actor=creator, target=child, request=request)
    return child


# Ochiq seans bilan joriy parolni taxmin qilish ham chegaralanadi (umumiy 'auth' chegarasi daqiqasiga 30 urinishga yo'l beradi)
CURRENT_PASSWORD_FAIL_LIMIT = 10
CURRENT_PASSWORD_FAIL_WINDOW = 900


def _password_matches(user: User, password) -> bool:
    """Kirgan foydalanuvchining joriy parolini tekshiradigan YAGONA joy."""
    from django.core.cache import cache

    key = f'password-check-fail:{user.pk}'
    if cache.get(key, 0) >= CURRENT_PASSWORD_FAIL_LIMIT:
        raise Throttled(wait=CURRENT_PASSWORD_FAIL_WINDOW)
    if not password:
        return False  # bo'sh maydon taxmin emas
    if user.check_password(password):
        cache.delete(key)
        return True
    count_failure(key, CURRENT_PASSWORD_FAIL_WINDOW)
    return False


def change_password(*, user: User, current_password: str, new_password: str, request=None):
    """Parolni o'zgartiradi. Qaytaradi: `password_changed_at`."""
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError as DjangoValidationError

    if not _password_matches(user, current_password):
        raise ValidationError({'detail': _("Joriy parol noto'g'ri")})
    if not new_password or new_password == current_password:
        raise ValidationError({'new_password': _("Yangi parol joriy paroldan farq qilishi kerak.")})
    try:
        validate_password(new_password, user)
    except DjangoValidationError as exc:
        raise ValidationError({'new_password': list(exc.messages)}) from None
    user.set_password(new_password)
    user.password_changed_at = timezone.now()
    user.must_change_password = False
    user.save(update_fields=['password', 'password_changed_at', 'must_change_password'])
    audit.record(action='auth.password_change', actor=user, request=request)
    end_other_sessions(user, request=request)  # parol o'zgardi — boshqa qurilmalardagi seanslar yopiladi (joriysi qoladi)
    detach_foreign_links([user], request=request)
    return user.password_changed_at


def end_other_sessions(user: User, *, request=None) -> int:
    """Joriy seansdan (`request.auth['sid']`) boshqa hamma seanslarni yopadi. Qaytaradi: yopilganlar soni."""
    from .models import UserSession
    from . import sessions

    current = (getattr(request, 'auth', None) or {}).get('sid') if request is not None else None
    others = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    if current:
        others = others.exclude(pk=current)
    count = 0
    for session in others:
        sessions.revoke(session)
        count += 1
    return count


# ---------------------------------------------------------------------------
# Parolni tiklash (telefon + SMS kod)
# ---------------------------------------------------------------------------
RESET_TOKEN_TTL = 600


def _accounts_by_phone(raw_phone: str):
    from apps.core import sms

    """Parol tiklash uchun: raqami TASDIQLANGAN akkauntlar va ularga bog'langan, shu raqamdagi rol-akkauntlar (rol ochilganda raqam
    nusxalanadi, tasdiq belgisi emas). Tasdiqlanmagan raqam yozib qo'yib birovning akkauntini tiklab bo'lmaydi (2026-12-06 audit)."""
    digits = sms.normalize_phone(raw_phone)
    candidates = [u for u in User.objects.filter(phone__in=sms.phone_variants(raw_phone), is_active=True)
                  if sms.normalize_phone(u.phone) == digits]
    groups = {u.link_group for u in candidates if u.phone_verified and u.link_group}
    return [u for u in candidates if u.phone_verified or (u.link_group and u.link_group in groups)]


def _accounts_by_email(email: str):
    """Faqat TASDIQLANGAN email bo'yicha (tasdiqlanmagan manzilga kod yuborib, birovning akkauntini tiklab bo'lmasin)."""
    return list(User.objects.filter(email__iexact=clean_text(email, 'email'), email_verified=True, is_active=True))


def _clean_email_input(email) -> str:
    from django.core.exceptions import ValidationError as DjangoValidationError
    from django.core.validators import validate_email

    value = clean_text(email, 'email').lower()
    try:
        if not value:
            raise DjangoValidationError('empty')
        validate_email(value)
    except DjangoValidationError:
        raise ValidationError({'email': _("To'g'ri email manzil kiriting.")}) from None
    return value[:254]


EMAIL_TAKEN_MESSAGE = _("Bu email boshqa akkauntda ishlatilgan.")


def _other_holders(email, exclude):
    """Shu emailga ega BOSHQA odamlarning akkauntlari. Bir odamning rol-akkauntlari (`link_group` bir xil) bitta emailda qoladi."""
    holders = User.objects.filter(email__iexact=clean_text(email, 'email'))
    if exclude is not None:
        holders = holders.exclude(pk=exclude.pk)
        if exclude.link_group:
            holders = holders.exclude(link_group=exclude.link_group)
    return holders


def email_taken(email, *, exclude=None, verified_only: bool = False) -> bool:
    """Bu email boshqa odamning akkauntida bormi (katta-kichik harf farqsiz)? `exclude` — tekshirilayotgan akkaunt: o'zi va unga
    bog'langan rol-akkauntlari hisobga olinmaydi. `verified_only` — faqat tasdiqlangan egasi borligini hisoblaydi (emailga kelgan
    kodni tasdiqlayotgan odam tasdiqlanmagan "band qilib qo'yilgan"ni siqib chiqaradi: `release_unverified_email`)."""
    if not clean_text(email, 'email'):
        return False
    holders = _other_holders(email, exclude)
    return (holders.filter(email_verified=True) if verified_only else holders).exists()


def release_unverified_email(email, *, exclude=None) -> None:
    """Email egasi kodni tasdiqladi: boshqa odamlarning akkauntlarida tasdiqlanmagan holda yozib qo'yilgan shu emailni olib tashlaydi
    (birovning emailini oldindan yozib qo'yib, egasini ro'yxatdan o'tkazmay qo'yishning oldini oladi)."""
    _other_holders(email, exclude).filter(email_verified=False).update(email='')


def password_reset_request(*, phone: str = '', email: str = '', request=None) -> dict:
    """1-qadam. `phone` -> SMS kod (raqam yo'q bo'lsa 404). `email` -> shu TASDIQLANGAN emailga kod; email topilmasa ham javob
    xuddi shunday (`sent: true`) — manzil bazada bor-yo'qligi oshkor bo'lmasin."""
    from apps.core import mailer

    from . import otp

    if email:
        email = email_check.check(email)  # bazada bor-yo'qligiga bog'liq emas, hammaga bir xil javob
        if not mailer.configured():
            raise mailer.EmailNotConfigured()  # akkaunt bor-yo'qligidan qat'i nazar bir xil javob
        known = bool(_accounts_by_email(email))
        result = otp.issue_email(scope='pwreset-email', email=email, silent=not known, in_background=True)
        if known:
            audit.record(action='auth.password_reset_request', actor=None, meta={'email': email[:3] + '***'}, request=request)
        return result
    if not _accounts_by_phone(phone):
        raise NotFound(_('Bunday raqam topilmadi'))
    result = otp.issue(scope='pwreset', phone=phone)
    audit.record(action='auth.password_reset_request', actor=None, meta={'phone': otp.sms.mask_phone(phone)}, request=request)
    return result


def password_reset_verify(*, code: str, phone: str = '', email: str = '') -> dict:
    """2-qadam: kod to'g'ri bo'lsa bir martalik `reset_token` (10 daqiqa)."""
    import hashlib
    import secrets

    from django.core.cache import cache

    from . import otp

    if email:
        email = _clean_email_input(email)
        otp.check_email(scope='pwreset-email', email=email, code=code)
        subject = {'email': email}
    else:
        otp.check(scope='pwreset', phone=phone, code=code)
        subject = {'phone': otp.sms.normalize_phone(phone)}
    token = secrets.token_urlsafe(32)
    cache.set(f'pwreset:token:{hashlib.sha256(token.encode()).hexdigest()}', subject, RESET_TOKEN_TTL)
    return {'reset_token': token, 'expires_in': RESET_TOKEN_TTL}


def password_reset_confirm(*, reset_token: str, password: str, request=None) -> dict:
    """3-qadam: yangi parol. Shu telefon/tasdiqlangan emaildagi hamma faol akkaunt (bitta odamning rol-akkauntlari) parolini yangilaydi,
    hamma seans va tokenlar bekor qilinadi."""
    import hashlib

    from django.contrib.auth.password_validation import validate_password
    from django.core.cache import cache
    from django.core.exceptions import ValidationError as DjangoValidationError
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    from . import sessions

    key = f'pwreset:token:{hashlib.sha256((reset_token or "").encode()).hexdigest()}'
    subject = cache.get(key)
    if not subject:
        raise ValidationError({'detail': _('Tiklash havolasi yaroqsiz yoki muddati o\'tgan. Qaytadan boshlang.')})
    if isinstance(subject, dict) and subject.get('email'):
        users = _accounts_by_email(subject['email'])
    else:  # eski token (faqat raqam matni) yoki {'phone': ...}
        users = _accounts_by_phone(subject.get('phone') if isinstance(subject, dict) else subject)
    if not users:
        raise NotFound(_('Akkaunt topilmadi.'))
    try:
        validate_password(password or '', users[0])
    except DjangoValidationError as exc:
        raise ValidationError({'password': list(exc.messages)}) from None
    cache.delete(key)  # bir martalik
    now = timezone.now()
    with transaction.atomic():
        for user in users:
            user.set_password(password)
            user.password_changed_at = now
            user.must_change_password = False  # yangi parolni hozirgina o'zi qo'ydi
            user.save(update_fields=['password', 'password_changed_at', 'must_change_password'])
            sessions.revoke_all(user)
            for token in OutstandingToken.objects.filter(user=user):
                BlacklistedToken.objects.get_or_create(token=token)
            audit.record(action='auth.password_reset', actor=user, target=user, request=request)
        # Parolni bilmay, avval bog'lab qo'yilgan begona akkauntlar endi `switch` bilan qaytib kira olmaydi
        detach_foreign_links(users, request=request)
    return {'ok': True}


# ---------------------------------------------------------------------------
# Ikki bosqichli tasdiqlash (2FA, SMS kod)
# ---------------------------------------------------------------------------
def two_factor_enable(*, user: User, password: str) -> dict:
    """SMS kod yuboradi; yoqish `two_factor_confirm` bilan tugaydi."""
    from . import otp

    if not _password_matches(user, password):
        raise ValidationError({'password': _("Parol noto'g'ri.")})
    if not user.phone:
        raise ValidationError({'detail': _("Avval profilda telefon raqamingizni kiriting.")})
    if user.two_factor_enabled:
        raise ValidationError({'detail': _('Ikki bosqichli tasdiqlash allaqachon yoqilgan.')})
    return otp.issue(scope='2fa-setup', phone=user.phone, payload={'user': str(user.id)})


def two_factor_confirm(*, user: User, code: str, request=None) -> dict:
    from . import otp

    payload = otp.check(scope='2fa-setup', phone=user.phone or '', code=code)
    if payload.get('user') != str(user.id):
        raise ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    user.two_factor_enabled = True
    user.save(update_fields=['two_factor_enabled'])
    audit.record(action='auth.2fa_enable', actor=user, target=user, request=request)
    detach_foreign_links([user], request=request)
    return {'enabled': True}


def two_factor_disable(*, user: User, password: str, request=None) -> dict:
    if not _password_matches(user, password):
        raise ValidationError({'password': _("Parol noto'g'ri.")})
    user.two_factor_enabled = False
    user.save(update_fields=['two_factor_enabled'])
    audit.record(action='auth.2fa_disable', actor=user, target=user, request=request)
    return {'enabled': False}


def two_factor_challenge(user: User) -> dict:
    """Loginda parol to'g'ri, lekin 2FA yoqilgan: SMS kod yuboriladi va `challenge_token` qaytadi (tokenlar HALI berilmaydi)."""
    import secrets

    from django.core.cache import cache

    from . import otp

    challenge = secrets.token_urlsafe(24)
    otp.issue(scope='2fa-login', phone=user.phone or '', payload={'user': str(user.id)})
    cache.set(f'2fa:challenge:{challenge}', str(user.id), TWO_FACTOR_CHALLENGE_TTL)  # 10 daqiqa (kod muddati 5 daqiqa bo'lgani bilan challenge uzaymasin)
    return {
        'two_factor_required': True, 'challenge_token': challenge, 'expires_in': otp.CODE_TTL,
        'retry_after': otp.RETRY_AFTER, 'phone_hint': otp.sms.mask_phone(user.phone or ''),
    }


def two_factor_login(*, challenge_token: str, code: str, request=None) -> User:
    """Loginning 2-bosqichi: kod to'g'ri bo'lsa foydalanuvchini qaytaradi (tokenni view beradi)."""
    from django.core.cache import cache

    from . import otp

    user_id = cache.get(f'2fa:challenge:{challenge_token}')
    user = User.objects.filter(pk=user_id, is_active=True).first() if user_id else None
    if user is None:
        raise ValidationError({'detail': _("Kirish so'rovi eskirgan. Qaytadan kiring.")})
    payload = otp.check(scope='2fa-login', phone=user.phone or '', code=code)
    if payload.get('user') != str(user.id):
        raise ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    cache.delete(f'2fa:challenge:{challenge_token}')
    return user


# ---------------------------------------------------------------------------
# Email va telefonni kod bilan tasdiqlash
# ---------------------------------------------------------------------------
def send_email_code(*, user: User) -> dict:
    from . import otp

    if not user.email:
        raise ValidationError({'detail': _("Avval profilda email manzilingizni kiriting.")})
    if user.email_verified:
        raise ValidationError({'detail': _('Email allaqachon tasdiqlangan.')})
    email_check.check(user.email)
    return otp.issue_email(scope='email-verify', email=user.email, payload={'user': str(user.id), 'email': user.email})


def verify_email(*, user: User, code: str, request=None) -> dict:
    from . import otp

    payload = otp.check_email(scope='email-verify', email=user.email or '', code=code)
    if payload.get('user') != str(user.id) or payload.get('email') != user.email:
        raise ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    if email_taken(user.email, exclude=user, verified_only=True):  # kod kutilayotganda boshqa odam tasdiqlab ulgurdi
        raise ValidationError({'email': EMAIL_TAKEN_MESSAGE})
    release_unverified_email(user.email, exclude=user)
    user.email_verified = True
    user.save(update_fields=['email_verified'])
    audit.record(action='auth.email_verified', actor=user, target=user, request=request)
    return {'verified': True}


def send_phone_code(*, user: User) -> dict:
    from . import otp

    if not user.phone:
        raise ValidationError({'detail': _("Avval profilda telefon raqamingizni kiriting.")})
    if user.phone_verified:
        raise ValidationError({'detail': _('Telefon allaqachon tasdiqlangan.')})
    return otp.issue(scope='phone-verify', phone=user.phone, payload={'user': str(user.id), 'phone': user.phone})


def verify_phone(*, user: User, code: str, request=None) -> dict:
    from . import otp

    payload = otp.check(scope='phone-verify', phone=user.phone or '', code=code)
    if payload.get('user') != str(user.id) or payload.get('phone') != user.phone:
        raise ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    user.phone_verified = True
    user.phone_verified_at = timezone.now()
    user.save(update_fields=['phone_verified', 'phone_verified_at'])
    audit.record(action='auth.phone_verified', actor=user, target=user, request=request)
    return {'verified': True}


PHONE_TOKEN_TTL = 30 * 60
TWO_FACTOR_CHALLENGE_TTL = 600  # 2FA challenge muddati kod muddatidan (5 daqiqa) mustaqil


def _clean_phone_input(phone) -> str:
    from apps.core.sms import normalize_phone

    from .serializers import clean_phone

    value = clean_phone(phone)
    if not value:
        raise ValidationError({'phone': _('Telefon raqamini kiriting.')})
    if not normalize_phone(value):  # SMS yuborib bo'lmaydigan uzunlik: provayder xatosi (502) emas, foydalanuvchi xatosi
        raise ValidationError({'phone': _("Telefon raqami noto'g'ri (masalan +998901234567).")})
    return value


def register_phone_request(*, phone: str) -> dict:
    """Ro'yxatdan o'tishdan OLDIN raqamga SMS kod yuboradi (5 xonali, 120 s; qayta yuborish — `retry_after`)."""
    from apps.core.sms import normalize_phone

    from . import otp

    phone = _clean_phone_input(phone)
    return otp.issue(scope='register-phone', phone=phone, payload={'phone': normalize_phone(phone)})


def register_phone_verify(*, phone: str, code: str) -> dict:
    """Kod to'g'ri bo'lsa `phone_token` qaytadi: uni `/auth/register/` ga `phone_token` sifatida yuboring (30 daqiqa, bir marta)."""
    from django.core.cache import cache

    from apps.core.sms import normalize_phone

    from . import otp

    phone = _clean_phone_input(phone)
    again = otp.recall(scope='register-phone', ident=phone, code=code)  # javob yo'qolib, o'sha kod qayta yuborildi
    if again is not None:
        return again
    payload = otp.check(scope='register-phone', phone=phone, code=code)
    if payload.get('phone') != normalize_phone(phone):
        raise ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    token = secrets.token_urlsafe(24)
    cache.set(f'phone-token:{token}', normalize_phone(phone), PHONE_TOKEN_TTL)
    result = {'phone_token': token, 'expires_in': PHONE_TOKEN_TTL}
    otp.remember(scope='register-phone', ident=phone, code=code, result=result)
    return result


def consume_phone_token(token: str, phone) -> bool:
    """Tokenni tekshirib BIR MARTA ishlatadi; ro'yxatdan o'tayotgan raqamga mos bo'lishi shart."""
    from django.core.cache import cache

    from apps.core.sms import normalize_phone

    stored = cache.get(f'phone-token:{token}')
    if not stored or stored != normalize_phone(phone or ''):
        raise ValidationError({'phone_token': _("Telefon tasdiqlash tokeni noto'g'ri yoki muddati o'tgan.")})
    cache.delete(f'phone-token:{token}')
    return True


def _require_current_password(user: User, password) -> None:
    """Tiklash kanali (telefon/email) o'zgarishidan oldin joriy parol: ochiq qolgan seans egasi o'z raqamini yozib, keyin parolni
    tiklab akkauntni egallab olmasin (2026-12-06 audit). Paroli yo'q (Google/Apple) akkauntda talab qilinmaydi."""
    if user.has_usable_password() and not _password_matches(user, password):
        raise ValidationError({'password': _("Joriy parol noto'g'ri.")})


def phone_change_request(*, user: User, phone: str, password: str | None = None) -> dict:
    """Raqamni o'zgartirish: joriy parol + YANGI raqamga kod (raqam tasdiqlangunga qadar eskisi o'zgarmaydi)."""
    from apps.core.sms import normalize_phone

    from . import otp

    _require_current_password(user, password)
    phone = _clean_phone_input(phone)
    return otp.issue(scope='phone-change', phone=phone, payload={'user': str(user.id), 'phone': normalize_phone(phone)})


def phone_change_confirm(*, user: User, phone: str, code: str, request=None) -> User:
    from apps.core.sms import normalize_phone

    from . import otp

    phone = _clean_phone_input(phone)
    payload = otp.check(scope='phone-change', phone=phone, code=code)
    if payload.get('user') != str(user.id) or payload.get('phone') != normalize_phone(phone):
        raise ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    user.phone = phone
    user.phone_verified = True
    user.phone_verified_at = timezone.now()
    user.save(update_fields=['phone', 'phone_verified', 'phone_verified_at'])
    audit.record(action='auth.phone_changed', actor=user, target=user, request=request)
    return user


EMAIL_TOKEN_TTL = 30 * 60


def register_email_request(*, email: str) -> dict:
    """Ro'yxatdan o'tishdan OLDIN emailga kod yuboradi (5 xonali, 120 s; qayta yuborish — `retry_after`)."""
    from . import otp

    email = email_check.check(email)  # xato yozilgan manzilga kod yubormaymiz — odam uni behuda kutadi
    if email_taken(email, verified_only=True):
        raise ValidationError({'email': EMAIL_TAKEN_MESSAGE})
    return otp.issue_email(scope='register-email', email=email, payload={'email': email})


def register_email_verify(*, email: str, code: str) -> dict:
    """Kod to'g'ri bo'lsa `email_token` qaytadi: uni `/auth/register/` ga `email_token` sifatida yuboring (30 daqiqa, bir marta)."""
    from django.core.cache import cache

    from . import otp

    email = _clean_email_input(email)
    again = otp.recall(scope='register-email', ident=email, code=code)  # javob yo'qolib, o'sha kod qayta yuborildi
    if again is not None:
        return again
    payload = otp.check_email(scope='register-email', email=email, code=code)
    if payload.get('email') != email:
        raise ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    token = secrets.token_urlsafe(24)
    cache.set(f'email-token:{token}', email, EMAIL_TOKEN_TTL)
    result = {'email_token': token, 'expires_in': EMAIL_TOKEN_TTL}
    otp.remember(scope='register-email', ident=email, code=code, result=result)
    return result


def consume_email_token(token: str, email) -> bool:
    """Tokenni tekshirib BIR MARTA ishlatadi; ro'yxatdan o'tayotgan emailga mos bo'lishi shart."""
    from django.core.cache import cache

    stored = cache.get(f'email-token:{token}')
    if not stored or stored != clean_text(email, 'email').lower():
        raise ValidationError({'email_token': _("Email tasdiqlash tokeni noto'g'ri yoki muddati o'tgan.")})
    cache.delete(f'email-token:{token}')
    return True


def email_change_request(*, user: User, email: str, password: str | None = None) -> dict:
    """Profildagi emailni qo'shish/o'zgartirish: YANGI manzilga kod (tasdiqlanguncha eskisi o'zgarmaydi). Joriy parol
    akkauntda bir marta ham tasdiqlangan email bo'lgan bo'lsa so'raladi; birinchi marta email qo'shishda shart emas."""
    from . import otp

    if user.email_ever_verified:
        _require_current_password(user, password)
    email = email_check.check(email)
    if email_taken(email, exclude=user, verified_only=True):
        raise ValidationError({'email': EMAIL_TAKEN_MESSAGE})
    return otp.issue_email(scope='email-change', email=email, payload={'user': str(user.id), 'email': email})


def email_change_confirm(*, user: User, email: str, code: str, request=None) -> User:
    from . import otp

    email = _clean_email_input(email)
    payload = otp.check_email(scope='email-change', email=email, code=code)
    if payload.get('user') != str(user.id) or payload.get('email') != email:
        raise ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    if email_taken(email, exclude=user, verified_only=True):
        raise ValidationError({'email': EMAIL_TAKEN_MESSAGE})
    release_unverified_email(email, exclude=user)
    user.email = email
    user.email_verified = True
    user.save(update_fields=['email', 'email_verified'])
    audit.record(action='auth.email_changed', actor=user, target=user, request=request)
    return user


def canonical_login(identifier) -> str:
    """Kirishdagi urinishlar hisoblagichi uchun: tasdiqlangan email bitta akkauntga tegishli bo'lsa — uning logini (kichik harfda), aks holda
    kiritilganning o'zi. Shunda bir akkauntga login va email bilan urinishlar BITTA hisoblagichga yig'iladi (urinish soni ikki baravar bo'lib qolmasin)."""
    identifier = clean_text(identifier, 'identifier')
    if '@' in identifier and not User.objects.filter(username=identifier).exists():
        matches = _accounts_by_email(identifier)
        if len(matches) == 1:
            return matches[0].username.lower()
    return identifier.lower()


# Hisob bo'yicha parol urinishlari (IP va so'rov egasidan qat'i nazar): kirish va akkaunt bog'lash BITTA hisoblagichdan foydalanadi
ACCOUNT_FAIL_LIMIT = 20
ACCOUNT_FAIL_WINDOW = 900


def account_fail_key(identifier) -> str:
    return f'login_fail_acct:{canonical_login(str(identifier).strip()[:150])}'


def count_failure(key: str, window: int) -> None:
    from django.core.cache import cache

    cache.add(key, 0, window)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, window)


def account_by_username(username, password) -> User | None:
    """Login bo'yicha akkaunt, katta-kichik harfdan qat'i nazar (`Kamron` = `kamron`). Aniq yozilgani birinchi. Faqat harf kattaligi
    bilan farq qiladigan bir nechta eski login bo'lsa — paroli mos kelgani (aynan bitta bo'lsa), aks holda `None`."""
    username = clean_text(username, 'username')
    if not username:
        return None
    matches = list(User.objects.filter(username__iexact=username))
    exact = next((u for u in matches if u.username == username), None)
    if exact is not None or len(matches) < 2:
        return exact or (matches[0] if matches else None)
    matches = [u for u in matches if u.check_password(password or '')]
    return matches[0] if len(matches) == 1 else None


def resolve_login(identifier, password) -> str:
    """Kirishda `username` maydoniga login YOKI tasdiqlangan email yozish mumkin. Avval login bo'yicha qidiriladi (ichida `@` bor
    loginlar bor). Email bo'yicha: parol aynan bitta akkauntga mos kelsa — o'sha login; hech biriga mos kelmasa — o'zgarishsiz
    (odatiy "login yoki parol noto'g'ri"); bir nechtasiga mos kelsa (bitta odamning rol-akkauntlari) — login so'raladi."""
    identifier = clean_text(identifier, 'identifier')
    if '@' not in identifier:
        account = account_by_username(identifier, password)
        return account.username if account is not None else identifier
    if User.objects.filter(username=identifier).exists():
        return identifier
    candidates = _accounts_by_email(identifier)
    if not candidates:
        account = account_by_username(identifier, password)  # ichida `@` bor eski login, harfi boshqacha yozilgan
        if account is not None:
            return account.username
        User().set_password(password or '')  # noma'lum email ham xuddi shuncha vaqt ketsin (bor-yo'qligi javob vaqtidan bilinmasin)
    matches = [u for u in candidates if u.check_password(password or '')]
    if len(matches) == 1:
        return matches[0].username
    if len(matches) > 1:
        raise ValidationError({'detail': _("Bu email bir nechta akkauntga bog'langan. Kirish uchun login (username) ni yozing.")})
    if not candidates and _unverified_email_owner(identifier, password):
        # Parol TO'G'RI bo'lgani uchun bu akkaunt egasi: faqat unga sababini aytamiz (begona odam email bor-yo'qligini bilolmaydi)
        raise ValidationError({'detail': _("Email hali tasdiqlanmagan. Login (username) bilan kiring va emailni profilda tasdiqlang.")})
    return identifier


def _unverified_email_owner(email: str, password) -> bool:
    users = list(User.objects.filter(email__iexact=email, email_verified=False, is_active=True))
    if not users:
        return False
    return any(u.check_password(password or '') for u in users)


def me_stats(user: User) -> dict:
    """Profildagi "Guruh / O'quvchi / Tajriba" raqamlari."""
    from apps.lessons.models import Course, Enrollment

    approved = Enrollment.Status.APPROVED
    groups = students = 0
    if user.role == User.Role.TEACHER:
        groups = Course.objects.filter(teacher=user).count()
        students = Enrollment.objects.filter(
            course__teacher=user, status=approved,
        ).values('student').distinct().count()
    elif user.role == User.Role.STUDENT:
        groups = Enrollment.objects.filter(student=user, status=approved).count()
    return {'groups': groups, 'students': students, 'experience_years': user.experience_years}


def deactivate_account(*, user: User, password: str | None = None, request=None) -> None:
    """Akkauntni o'chirish = FAOLSIZLANTIRISH: kirib bo'lmaydi, hamma seans va tokenlar bekor, ma'lumotlar (kurslar,
    darslar, xabarlar, natijalar) saqlanadi — admin qayta yoqa oladi. O'qituvchining kurslari arxivlanadi (`is_active=False`).
    Admin akkauntlari o'zini o'chira olmaydi."""
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    from . import sessions

    if user.role in (User.Role.ADMIN, User.Role.SUPER_ADMIN) or user.is_superuser:
        raise PermissionDenied(_("Admin akkauntini o'zingiz o'chira olmaysiz."))
    if password is not None and not _password_matches(user, password):
        raise ValidationError({'password': _("Parol noto'g'ri.")})
    with transaction.atomic():
        user.is_active = False
        user.save(update_fields=['is_active'])
        if user.role == User.Role.TEACHER:
            from apps.lessons.models import Course

            Course.objects.filter(teacher=user).update(is_active=False)
        sessions.revoke_all(user)
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)
        audit.record(action='account.deactivate', actor=user, target=user, request=request)


def find_by_username(users, username) -> User | None:
    """`users` ichidan login bo'yicha: aniq yozilgani birinchi, bo'lmasa harf kattaligidan qat'i nazar aynan bitta mos kelgani."""
    username = clean_text(username, 'username')
    exact = users.filter(username=username).first()
    if exact is not None:
        return exact
    loose = list(users.filter(username__iexact=username)[:2])
    return loose[0] if len(loose) == 1 else None


def _student_by_username(username: str) -> User:
    """Aniq moslik birinchi; topilmasa — katta/kichik harfdan qat'i nazar,
    FAQAT bitta o'quvchi mos kelsagina (mobil klaviatura birinchi harfni
    katta qilib yuborishi mumkin). `krv006` va `KRV006` ikkalasi ham mavjud
    bo'lsa va aniq mos kelmasa — qaysi bolaga ulanayotgani noaniq, rad etiladi."""
    student = find_by_username(User.objects.filter(role=User.Role.STUDENT), username)
    if student is None:
        raise NotFound(_("Bunday o'quvchi topilmadi."))
    return student


LINK_RETRY_AFTER = 24 * 3600  # rad etilgan so'rovni qayta yuborishgacha (soniya)


@transaction.atomic
def request_link(
    *, parent: User, invite_code: str | None = None, username: str | None = None, request=None,
) -> tuple[ParentChildLink, bool]:
    """O'quvchi logini (`username`) yoki taklif kodi (`invite_code`) orqali
    so'rov — o'quvchi tasdig'igacha PENDING (rozilik oqimi). Ikkalasidan
    biri yetarli; ikkalasi ham kelsa, login ustun."""
    from django.core.cache import cache

    if username:
        student = _student_by_username(username)
    else:
        try:
            student = User.objects.get(invite_code=clean_text(invite_code, 'invite_code').upper(), role=User.Role.STUDENT)
        except User.DoesNotExist:
            raise NotFound(_('Bunday taklif kodi topilmadi.'))

    link, created = ParentChildLink.objects.get_or_create(
        parent=parent, student=student,
        defaults={'status': ParentChildLink.Status.PENDING},
    )
    notify = created
    if not created and link.status == ParentChildLink.Status.DECLINED:
        # rad etilgan so'rovni darhol qayta-qayta yuborib o'quvchini bezovta qilib bo'lmaydi (2026-12-06 audit)
        since = timezone.now() - link.responded_at if link.responded_at else None
        if since is not None and since.total_seconds() < LINK_RETRY_AFTER:
            raise Throttled(
                wait=int(LINK_RETRY_AFTER - since.total_seconds()),
                detail=str(_("O'quvchi so'rovni rad etgan. Qayta so'rovni keyinroq yuborish mumkin.")),
            )
        link.status = ParentChildLink.Status.PENDING
        link.responded_at = None
        link.save(update_fields=['status', 'responded_at'])
        notify = True
    if created and not cache.add(f'link-request-notified:{parent.pk}:{student.pk}', 1, LINK_RETRY_AFTER):
        # so'rov yuborib-bekor qilib o'quvchini bezovta qilib bo'lmaydi: xabar (va eslatma) sutkasiga bir marta
        notify = False
        link.reminded_at = timezone.now()
        link.save(update_fields=['reminded_at'])
    audit.record(action='link.request', actor=parent, target=link, request=request)
    if notify:
        _notify_link_request(link, request=request)
    return link, created


def _notify_link_request(link: ParentChildLink, *, request=None) -> None:
    """O'quvchiga yangi bog'lanish so'rovi haqida xabar. Xato so'rovning o'zini to'xtatmaydi."""
    from apps.notifications import services as notification_services

    name = _display_name(link.parent)
    try:
        notification_services.send_event(
            sender=link.parent, recipients=[link.student], kind='link.request', link_type='link', link_id=str(link.pk),
            description=lambda: _("%(name)s sizga bog'lanish so'rovini yubordi.") % {'name': name},
            data={'parent_id': str(link.parent_id), 'link_id': str(link.pk), 'name': name}, request=request,
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger('apps').exception('link.request bildirishnomasi yuborilmadi')


@transaction.atomic
def respond_link(*, student: User, link_id, action: str, request=None) -> ParentChildLink:
    """O'quvchi so'rovni tasdiqlaydi/rad etadi. Tasdiqlanganini keyin bekor qilishi ham mumkin."""
    try:
        link = ParentChildLink.objects.get(pk=link_id, student=student)
    except ParentChildLink.DoesNotExist:
        raise NotFound(_("So'rov topilmadi."))
    previous = link.status
    link.status = (
        ParentChildLink.Status.APPROVED if action == 'approve' else ParentChildLink.Status.DECLINED
    )
    link.responded_at = timezone.now()
    link.save(update_fields=['status', 'responded_at'])
    audit.record(action=f'link.{action}', actor=student, target=link, request=request)
    if action == 'decline':
        _notify_link_revoked(link, by=student, previous=previous, request=request)
    elif previous != ParentChildLink.Status.APPROVED:
        _notify_link_approved(link, request=request)
    return link


def _display_name(user: User) -> str:
    return (f'{user.first_name} {user.last_name}'.strip()) or user.username


def _notify_link_approved(link: ParentChildLink, *, request=None) -> None:
    """Ota-onaga: "X bog'lanish so'rovingizni tasdiqladi" (avval jim edi: ota-ona tasdiq bo'lganini bilmasdi)."""
    from apps.notifications import services as notification_services

    name = _display_name(link.student)
    try:
        notification_services.send_event(
            sender=link.student, recipients=[link.parent], kind='link.approved',
            description=lambda: _("%(name)s bog'lanish so'rovingizni tasdiqladi.") % {'name': name},
            data={'student_id': str(link.student_id), 'parent_id': str(link.parent_id), 'name': name}, request=request,
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger('apps').exception('link.approved bildirishnomasi yuborilmadi')


def _notify_link_revoked(link: ParentChildLink, *, by: User, previous: str, request=None) -> None:
    """Bog'lanish uzilganda (o'quvchi rad etdi/uzdi yoki ota-ona uzdi) ikkinchi tomonga `link.revoked` bildirishnomasi.
    Xato asosiy amalni to'xtatmaydi."""
    from apps.notifications import services as notification_services

    to_parent = by.pk == link.student_id
    other = link.parent if to_parent else link.student
    who = link.student if to_parent else link.parent
    try:
        notification_services.send_event(
            sender=by, recipients=[other], kind='link.revoked',
            description=(
                lambda: (_("%(name)s bog'lanishni uzdi.") if previous == ParentChildLink.Status.APPROVED
                         else _("%(name)s bog'lanish so'rovini rad etdi.")) % {'name': _display_name(who)}
            ),
            data={'student_id': str(link.student_id), 'parent_id': str(link.parent_id), 'name': _display_name(who),
                  'previous_status': previous},
            request=request,
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger('apps').exception('link.revoked bildirishnomasi yuborilmadi')


def _own_link(*, parent: User, link_id) -> ParentChildLink:
    try:
        return ParentChildLink.objects.select_related('parent', 'student').get(pk=link_id, parent=parent)
    except (ParentChildLink.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("So'rov topilmadi."))


@transaction.atomic
def cancel_link(*, parent: User, link_id, request=None) -> None:
    """Ota-ona o'zi yuborgan, hali javob berilmagan (PENDING) so'rovni bekor qiladi — yozuv o'chadi."""
    link = _own_link(parent=parent, link_id=link_id)
    if link.status != ParentChildLink.Status.PENDING:
        raise ValidationError({'detail': _("Faqat javob kutilayotgan so'rovni bekor qilish mumkin.")})
    audit.record(action='link.cancel', actor=parent, target=link, request=request)
    link.delete()


LINK_REMIND_INTERVAL_SECONDS = 24 * 3600


@transaction.atomic
def remind_link(*, parent: User, link_id, request=None) -> ParentChildLink:
    """Kutilayotgan so'rov bo'yicha o'quvchiga qayta bildirishnoma (sutkasiga 1 marta; oshsa 429 + `retry_after`)."""
    link = _own_link(parent=parent, link_id=link_id)
    if link.status != ParentChildLink.Status.PENDING:
        raise ValidationError({'detail': _("Eslatma faqat javob kutilayotgan so'rov uchun yuboriladi.")})
    now = timezone.now()
    if link.reminded_at is not None:
        elapsed = (now - link.reminded_at).total_seconds()
        if elapsed < LINK_REMIND_INTERVAL_SECONDS:
            raise Throttled(wait=LINK_REMIND_INTERVAL_SECONDS - elapsed, detail=str(_("Eslatma sutkasiga bir marta yuboriladi.")))
    link.reminded_at = now
    link.save(update_fields=['reminded_at', 'updated_at'])
    from apps.notifications import services as notification_services

    try:
        notification_services.send_event(
            sender=parent, recipients=[link.student], kind='link.remind', link_type='link', link_id=str(link.pk),
            description=lambda: _("%(name)s bog'lanish so'rovini tasdiqlashingizni kutmoqda.") % {'name': _display_name(parent)},
            data={'parent_id': str(parent.pk), 'link_id': str(link.pk), 'name': _display_name(parent)}, request=request,
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger('apps').exception('link.remind bildirishnomasi yuborilmadi')
    audit.record(action='link.remind', actor=parent, target=link, request=request)
    return link


@transaction.atomic
def unlink_child(*, parent: User, link_id, request=None) -> None:
    """Ota-ona tasdiqlangan bog'lanishni o'zi uzadi: bog'lanish o'chadi, shu ota-ona bergan rozilik yozuvlari bekor qilinadi,
    o'quvchiga xabar boradi. Qayta ulash uchun yangi so'rov kerak."""
    link = _own_link(parent=parent, link_id=link_id)
    if link.status != ParentChildLink.Status.APPROVED:
        raise ValidationError({'detail': _("Faqat tasdiqlangan bog'lanishni uzish mumkin (kutilayotganini bekor qiling).")})
    Consent.objects.filter(student=link.student, granted_by=parent).delete()
    audit.record(action='link.unlink', actor=parent, target=link, request=request)
    _notify_link_revoked(link, by=parent, previous=ParentChildLink.Status.APPROVED, request=request)
    link.delete()


FOCUS_ALERT_MAX = 20


def set_focus_alert_after(*, parent: User, link_id, value, request=None) -> ParentChildLink:
    """Kuzatuvchi farzandi darsdan necha marta chiqqanda xabar olishini tanlaydi (1-20, standart 3)."""
    if isinstance(value, bool) or not str(value).strip().isdecimal() or not 1 <= int(value) <= FOCUS_ALERT_MAX:
        raise ValidationError({'focus_alert_after': _('1 dan 20 gacha butun son kerak.')})
    link = _own_link(parent=parent, link_id=link_id)
    link.focus_alert_after = int(value)
    link.save(update_fields=['focus_alert_after', 'updated_at'])
    audit.record(action='link.focus_alert_after', actor=parent, target=link, meta={'value': int(value)}, request=request)
    return link


def expire_link_requests(*, now=None) -> int:
    """Muddati o'tgan (LINK_REQUEST_TTL_DAYS) PENDING so'rovlarni o'chiradi. Qaytaradi: nechtasi."""
    from datetime import timedelta

    from django.conf import settings

    cutoff = (now or timezone.now()) - timedelta(days=settings.LINK_REQUEST_TTL_DAYS)
    deleted, _details = ParentChildLink.objects.filter(status=ParentChildLink.Status.PENDING, created_at__lt=cutoff).delete()
    return deleted


USERNAME_SUGGESTION_COUNT = 3


def username_availability(username: str) -> dict:
    """Login bandligini tekshiradi; band yoki yaroqsiz bo'lsa serverda bo'shligi tekshirilgan takliflar beradi."""
    import re

    from django.core.exceptions import ValidationError as DjangoValidationError

    from django.contrib.auth.validators import UnicodeUsernameValidator

    username = clean_text(username, 'username').lower()  # saqlanadigan ko'rinishi
    if not username:
        raise ValidationError({'username': _('Login kiriting.')})
    valid = len(username) <= 150
    try:
        UnicodeUsernameValidator()(username)  # faqat format (band-emasligi pastda alohida tekshiriladi)
    except DjangoValidationError:
        valid = False
    taken = valid and User.objects.filter(username__iexact=username).exists()
    result = {'username': username, 'valid': valid, 'available': valid and not taken, 'suggestions': []}
    if result['available']:
        return result
    base = re.sub(r'[^A-Za-z0-9_.]', '', username)[:24] or 'user'
    candidates = [f'{base}{sep}{suffix}' for suffix in ('2', '3', '7', '10', '21', '99') for sep in ('_', '')]
    candidates += [f'{base}.{secrets.randbelow(900) + 100}' for _i in range(4)]
    existing = {u.lower() for u in User.objects.filter(username__iregex='^(' + '|'.join(re.escape(c) for c in candidates) + ')$').values_list('username', flat=True)}
    result['suggestions'] = [c for c in dict.fromkeys(candidates) if c.lower() not in existing][:USERNAME_SUGGESTION_COUNT]
    return result


@transaction.atomic
def set_consent(*, parent: User, student: User, kind: str, granted: bool, request=None) -> Consent:
    """Rozilik bayrog'i — faqat tasdiqlangan bog'lanishdagi ota-ona o'zgartira oladi."""
    is_linked = ParentChildLink.objects.filter(
        parent=parent, student=student, status=ParentChildLink.Status.APPROVED
    ).exists()
    if not is_linked:
        raise PermissionDenied(_("Bu o'quvchi sizga bog'lanmagan."))
    previous = Consent.objects.filter(student=student, kind=kind).values_list('granted', flat=True).first()
    consent, _created = Consent.objects.update_or_create(
        student=student, kind=kind,
        defaults={'granted': granted, 'granted_by': parent},
    )
    audit.record(
        action='consent.set', actor=parent, target=consent,
        meta={'kind': kind, 'granted': granted}, request=request,
    )
    if previous is None or previous != granted:
        _notify_teachers_consent_changed(parent=parent, student=student, kind=kind, granted=granted, request=request)
    return consent


CONSENT_LABELS = {
    Consent.Kind.RECORDING: _('dars yozib olish'), Consent.Kind.CAMERA: _('kamera'), Consent.Kind.ANALYTICS: _('faollik tahlili'),
}


def _notify_teachers_consent_changed(*, parent: User, student: User, kind: str, granted: bool, request=None) -> None:
    """Rozilik o'zgarganda shu o'quvchi qatnashadigan kurslarning o'qituvchilariga `consent.changed` bildirishnomasi."""
    from apps.lessons.models import Enrollment
    from apps.notifications import services as notification_services

    teacher_ids = set(
        Enrollment.objects.filter(student=student, status=Enrollment.Status.APPROVED).values_list('course__teacher_id', flat=True)
    )
    teachers = list(User.objects.filter(pk__in=teacher_ids))
    if not teachers:
        return
    state = (_('ruxsat berildi') if granted else _("o'chirildi"))
    try:
        notification_services.send_event(
            sender=parent, recipients=teachers, kind='consent.changed',
            description=lambda: _('%(name)s: %(what)s uchun rozilik %(state)s.') % {'name': _display_name(student), 'what': CONSENT_LABELS.get(kind, kind), 'state': state},
            data={'student_id': str(student.pk), 'kind': kind, 'granted': granted, 'name': _display_name(student)},
            request=request,
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger('apps').exception('consent.changed bildirishnomasi yuborilmadi')


# ── Login jurnali: IP/qurilma o'zgarishini aniqlash (EduTech nazorat) ───────

def _device_seen(user: User, user_agent: str, device_name: str) -> bool:
    """Shu qurilmadan OLDIN ham kirilganmi (faqat oxirgi kirish emas, butun tarix). Qurilma `login_devices` dagidek aniqlanadi:
    ko'rsatiladigan nom + turi, shuning uchun brauzer versiyasi yangilansa qurilma "yangi" bo'lib qolmaydi."""
    from apps.core.models import AuditLog

    from .sessions import parse_device, parse_ua

    def key(agent, name):
        return parse_device(agent or '', name or ''), parse_ua(agent or '')['device_type']

    past = AuditLog.objects.filter(actor=user, action='auth.login').order_by().values_list('meta__user_agent', 'meta__device_name').distinct()
    return key(user_agent, device_name) in {key(agent, name) for agent, name in past}


def record_login(*, user: User, request, session_id=None) -> dict:
    """Har muvaffaqiyatli logindan keyin chaqiriladi (LoginView).

    Oxirgi login bilan solishtiradi: IP yoki qurilma (User-Agent) o'zgargan
    bo'lsa meta'da belgilanadi — ota-ona/admin "boshqa joydan kirildi"ni
    darhol ko'radi. Yozuv AuditLog'da (action='auth.login').
    """
    from apps.core.models import AuditLog

    user_agent = (request.META.get('HTTP_USER_AGENT') or '')[:300]
    device_name = (request.META.get('HTTP_X_DEVICE_NAME') or '').strip()[:120]
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    ip = xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR')

    last = (
        AuditLog.objects
        .filter(actor=user, action='auth.login')
        .order_by('-created_at')
        .first()
    )
    from .sessions import city_for_ip

    meta = {
        'user_agent': user_agent,
        'device_name': device_name,  # mobil ilova qurilma modeli (bir nechta telefonni ajratadi)
        'location': city_for_ip(ip) if ip else '',
        'first_login': last is None,
        'new_ip': bool(last and str(last.ip_address or '') != str(ip or '')),
        'new_device': bool(last) and not _device_seen(user, user_agent, device_name),
        'session_id': str(session_id) if session_id else '',
    }
    if AuditLog.objects.filter(  # ota-ona "Bu farzandim" deb tanigan qurilma qayta "yangi" hisoblanmaydi
        actor=user, action='auth.login', meta__user_agent=user_agent, meta__recognized=True,
    ).exists():
        meta['new_device'] = False
        meta['recognized'] = True
    audit.record(action='auth.login', actor=user, meta=meta, request=request)
    if meta['new_device'] and user.role == User.Role.STUDENT:
        _notify_parents_new_device(user, user_agent=user_agent, ip=ip, request=request)
    return meta


def _notify_parents_new_device(student: User, *, user_agent: str, ip, request=None) -> None:
    """Farzand yangi qurilmadan kirganda bog'langan (tasdiqlangan) ota-onalarga `security.new_device` (ota-ona uni sozlamalarda
    o'chirib qo'ygan bo'lsa yuborilmaydi)."""
    from apps.notifications import services as notification_services

    from .sessions import parse_device

    parents = list(User.objects.filter(
        child_links__student=student, child_links__status=ParentChildLink.Status.APPROVED, notify_child_new_device=True,
    ).distinct())
    if not parents:
        return
    device = parse_device(user_agent, request.META.get('HTTP_X_DEVICE_NAME', '') if request is not None else '')
    try:
        notification_services.send_event(
            sender=student, recipients=parents, kind='security.new_device', link_type='login', link_id='',
            description=lambda: (_('%(name)s yangi qurilmadan kirdi: %(device)s') % {'name': _display_name(student), 'device': device}
                         + (f' · {ip}' if ip else '') + '. ' + _("Bu siz kuzatayotgan o'quvchimi?")),
            data={'student_id': str(student.pk), 'device': device, 'ip': str(ip or ''), 'at': timezone.now().isoformat(),
                  'name': _display_name(student)},
            request=request,
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger('apps').exception('security.new_device bildirishnomasi yuborilmadi')


def login_history(
    *, viewer: User, student_id=None, limit: int = 50, request=None, date_from=None, date_to=None, device_type=None,
) -> list:
    """Login tarixi: o'zi uchun; ota-ona TASDIQLANGAN bolasi uchun ham (`analytics` roziligi o'chiq bo'lsa 403 `consent_required`).
    Har yozuvda: qurilma (`device`, `browser`, `os`, `device_type`), joylashuv, `session_id`/`session_active`/`duration_seconds`
    (seans bog'langan bo'lsa), `recognized`. Filtrlar: `date_from`/`date_to` (vaqt), `device_type` (phone|tablet|computer)."""
    from apps.core.models import AuditLog

    from . import consent

    target = viewer
    if student_id:
        target = consent.approved_child(viewer, student_id)
        consent.require(target, 'analytics')

    rows = AuditLog.objects.filter(actor=target, action='auth.login').order_by('-created_at')
    if date_from:
        rows = rows.filter(created_at__gte=date_from)
    if date_to:
        rows = rows.filter(created_at__lte=date_to)
    rows = list(rows[: limit if not device_type else limit * 5])
    from .models import UserSession
    from .sessions import city_for_ip, country_for_ip, parse_device, parse_ua

    sessions_by_id = {
        str(s.pk): s for s in UserSession.objects.filter(pk__in=[r.meta.get('session_id') for r in rows if (r.meta or {}).get('session_id')])
    }
    own = target == viewer and request is not None
    current_ua = (request.META.get('HTTP_USER_AGENT') or '')[:300] if own else None
    xff = request.META.get('HTTP_X_FORWARDED_FOR') if own else None
    current_ip = (xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR')) if own else None
    result, current_marked = [], False
    for r in rows:
        meta = r.meta or {}
        agent = meta.get('user_agent', '')
        parsed = parse_ua(agent)
        if device_type and parsed['device_type'] != device_type:
            continue
        is_current = False
        if own and not current_marked and agent == current_ua and str(r.ip_address or '') == str(current_ip or ''):
            is_current = current_marked = True  # shu qurilmadagi eng so'nggi kirish
        session = sessions_by_id.get(meta.get('session_id') or '')
        duration = None
        if session is not None:
            stop = session.revoked_at or session.last_active
            duration = max(0, int((stop - session.created_at).total_seconds()))
        result.append({
            'id': str(r.pk),
            'at': r.created_at,
            'ip': r.ip_address,
            'user_agent': agent,
            'device': parse_device(agent),
            'browser': parsed['browser'],
            'os': parsed['os'],
            'device_type': parsed['device_type'],
            'location': meta.get('location') or (city_for_ip(r.ip_address) if r.ip_address else '') or None,
            'country': (country_for_ip(r.ip_address) if r.ip_address else '') or None,
            'new_ip': meta.get('new_ip', False),
            'new_device': meta.get('new_device', False),
            'recognized': bool(meta.get('recognized')),
            'is_current': is_current,
            'session_id': meta.get('session_id') or None,
            'session_active': (session.revoked_at is None) if session is not None else None,
            'duration_seconds': duration,
        })
        if len(result) >= limit:
            break
    return result


def login_devices(*, viewer: User, student_id=None, request=None, date_from=None, date_to=None, device_type=None) -> list:
    """Kirish tarixi QURILMALAR bo'yicha: har qurilma bitta qator (har kirish alohida emas), oxirgi kirish vaqti va soni bilan.

    Qurilma = ko'rsatiladigan nom (mobil ilova `X-Device-Name` yuborsa — model, aks holda brauzer + tizim) va turi (phone | tablet | computer).
    IP qurilmani aniqlamaydi (mobil tarmoqda IP tez-tez o'zgaradi), shuning uchun u faqat OXIRGI kirishdan olinadi. Ruxsatlar
    `login_history` bilan bir xil (ota-ona faqat tasdiqlangan bolaniki, `analytics` roziligi bilan)."""
    from apps.core.models import AuditLog

    from . import consent
    from .models import UserSession
    from .sessions import city_for_ip, country_for_ip, parse_device, parse_ua

    target = viewer
    if student_id:
        target = consent.approved_child(viewer, student_id)
        consent.require(target, 'analytics')

    rows = AuditLog.objects.filter(actor=target, action='auth.login').order_by('-created_at')
    if date_from:
        rows = rows.filter(created_at__gte=date_from)
    if date_to:
        rows = rows.filter(created_at__lte=date_to)
    rows = rows[:5000]

    active = {str(pk) for pk in UserSession.objects.filter(user=target, revoked_at__isnull=True).values_list('pk', flat=True)}
    own = target == viewer and request is not None
    current_key = None
    if own:
        current_agent = (request.META.get('HTTP_USER_AGENT') or '')[:300]
        current_key = (parse_device(current_agent, request.META.get('HTTP_X_DEVICE_NAME', '')), parse_ua(current_agent)['device_type'])

    devices: dict = {}
    for r in rows:  # yangidan eskiga: guruhdagi birinchi qator — oxirgi kirish
        meta = r.meta or {}
        agent = meta.get('user_agent', '')
        parsed = parse_ua(agent)
        if device_type and parsed['device_type'] != device_type:
            continue
        label = parse_device(agent, meta.get('device_name', ''))
        key = (label, parsed['device_type'])
        item = devices.get(key)
        if item is None:
            devices[key] = item = {
                'device': label,
                'browser': parsed['browser'],
                'os': parsed['os'],
                'device_type': parsed['device_type'],
                'last_login_at': r.created_at,
                'last_ip': r.ip_address,
                'location': meta.get('location') or (city_for_ip(r.ip_address) if r.ip_address else '') or None,
                'country': (country_for_ip(r.ip_address) if r.ip_address else '') or None,
                'login_count': 0,
                'first_login_at': r.created_at,
                'session_active': False,
                'is_current': own and key == current_key,
                'last_login_id': str(r.pk),
                '_session_ids': set(),
            }
        item['login_count'] += 1
        item['first_login_at'] = r.created_at
        if meta.get('session_id'):
            item['_session_ids'].add(str(meta['session_id']))
        if meta.get('session_id') and meta['session_id'] in active:
            item['session_active'] = True

    # "Oxirgi faollik": shu qurilma seanslari oxirgi marta ishlatilgan payt (mobil ilova uzoq seans bilan ishlaydi — yangi
    # "kirish" bo'lmasa ham faollik yangilanadi; ~soatiga bir). Seans ma'lumoti bo'lmasa — oxirgi kirish vaqti.
    all_ids = set().union(*(d['_session_ids'] for d in devices.values())) if devices else set()
    seen = {
        str(pk): last for pk, last in UserSession.objects.filter(user=target, pk__in=list(all_ids)).values_list('pk', 'last_active')
    } if all_ids else {}
    for item in devices.values():
        session_ids = item.pop('_session_ids')
        stamps = [seen[sid] for sid in session_ids if sid in seen]
        item['last_seen_at'] = max([item['last_login_at'], *stamps])
        # Shu qurilmaning (eng oxirgi ishlatilgan) FAOL seansi — tarixdan ham "Chiqarish" (`DELETE /auth/sessions/<id>/`) uchun
        live = [sid for sid in session_ids if sid in active]
        item['session_id'] = max(live, key=lambda sid: seen.get(sid) or item['last_login_at']) if live else None
    return sorted(devices.values(), key=lambda item: item['last_seen_at'], reverse=True)  # oxirgi faol qurilma birinchi


@transaction.atomic
def recognize_login(*, parent: User, login_id, request=None) -> dict:
    """"Bu farzandim": shu kirish qurilmasi tanish deb belgilanadi — keyingi kirishlar "yangi qurilma" xabarini bermaydi."""
    from apps.core.models import AuditLog

    from . import consent

    try:
        row = AuditLog.objects.select_related('actor').get(pk=login_id, action='auth.login')
    except (AuditLog.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Kirish topilmadi.'))
    if row.actor is None:
        raise NotFound(_('Kirish topilmadi.'))
    consent.approved_child(parent, row.actor_id)
    row.meta = {**(row.meta or {}), 'recognized': True, 'recognized_by': str(parent.pk), 'new_device': False}
    row.save(update_fields=['meta', 'updated_at'])
    audit.record(action='auth.login_recognized', actor=parent, target=row, request=request)
    return {'id': str(row.pk), 'recognized': True}


def child_sessions(*, parent: User, student_id) -> list:
    """Farzandning seanslari (faol va yaqinda tugaganlar): ota-ona "Sessiyani tugatish" tugmasi uchun."""
    from . import consent
    from .models import UserSession
    from .sessions import parse_ua

    student = consent.approved_child(parent, student_id)
    rows = []
    for session in UserSession.objects.filter(user=student).order_by('-last_active')[:30]:
        parsed = parse_ua(session.user_agent)
        rows.append({
            'id': str(session.pk), 'device': session.device, 'browser': parsed['browser'], 'os': parsed['os'],
            'device_type': parsed['device_type'], 'ip': session.ip, 'city': session.city or None,
            'created_at': session.created_at, 'last_active': session.last_active, 'active': session.revoked_at is None,
            'revoked_at': session.revoked_at,
        })
    return rows


def _notify_child_sessions_ended(parent: User, student: User, *, count: int, request=None) -> None:
    from apps.notifications import services as notification_services

    try:
        notification_services.send_event(
            sender=parent, recipients=[student], kind='security.session_ended',
            description=lambda: _('%(name)s qurilmalaringizdagi %(count)s ta seansni tugatdi.') % {'name': _display_name(parent), 'count': count},
            data={'parent_id': str(parent.pk), 'count': count}, request=request,
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger('apps').exception('security.session_ended bildirishnomasi yuborilmadi')


@transaction.atomic
def end_child_session(*, parent: User, student_id, session_id, request=None) -> None:
    from . import consent, sessions
    from .models import UserSession

    student = consent.approved_child(parent, student_id)
    session = UserSession.objects.filter(pk=session_id, user=student, revoked_at__isnull=True).first()
    if session is None:
        raise NotFound(_('Seans topilmadi.'))
    sessions.revoke(session)
    audit.record(action='auth.child_session_end', actor=parent, target=session, request=request)
    _notify_child_sessions_ended(parent, student, count=1, request=request)


@transaction.atomic
def end_all_child_sessions(*, parent: User, student_id, request=None) -> int:
    from . import consent, sessions
    from .models import UserSession

    student = consent.approved_child(parent, student_id)
    active = list(UserSession.objects.filter(user=student, revoked_at__isnull=True))
    for session in active:
        sessions.revoke(session)
    if active:
        audit.record(action='auth.child_sessions_end_all', actor=parent, target=student, meta={'count': len(active)}, request=request)
        _notify_child_sessions_ended(parent, student, count=len(active), request=request)
    return len(active)


CERTIFICATE_TYPES = {  # kengaytma -> fayl boshidagi imzo(lar); boshqa turlar (html, svg, ...) qabul qilinmaydi
    '.pdf': (b'%PDF',),
    '.png': (b'\x89PNG\r\n\x1a\n',),
    '.jpg': (b'\xff\xd8\xff',),
    '.jpeg': (b'\xff\xd8\xff',),
    '.webp': (b'RIFF',),
}
CERTIFICATE_MAX_MB = 10


def _validate_certificate_file(file) -> None:
    """Sertifikat faqat PDF yoki rasm (PNG/JPG/WEBP): kengaytma va fayl boshidagi imzo tekshiriladi (2026-12-06 audit)."""
    name = getattr(file, 'name', '') or ''
    suffix = '.' + name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    if suffix not in CERTIFICATE_TYPES:
        raise ValidationError({'file': [_('Faqat PDF, PNG, JPG yoki WEBP fayl yuklash mumkin.')]})
    if (getattr(file, 'size', 0) or 0) > CERTIFICATE_MAX_MB * 1024 * 1024:
        raise ValidationError({'file': [_('Fayl %(mb)s MB dan katta.') % {'mb': CERTIFICATE_MAX_MB}]})
    head = file.read(12)
    file.seek(0)
    if not head.startswith(CERTIFICATE_TYPES[suffix]) or (suffix == '.webp' and head[8:12] != b'WEBP'):
        raise ValidationError({'file': [_('Fayl mazmuni kengaytmasiga mos emas.')]})


def upload_certificate(*, teacher: User, file, title: str = '', issuer: str = '', issued_year=None) -> TeacherCertificate:
    """Sertifikat yuklash. 2026-11-10: admin tasdig'i amalda ishlatilmagani uchun sertifikat doim "Tekshirilmoqda" bo'lib qolardi
    (Trello: "profile qismda xato") — endi yuklangan zahoti `verified`. Admin baribir rad eta oladi (`review_certificate`).
    Admin tasdig'ini qaytarish: `CERTIFICATES_AUTO_VERIFY=False` (sozlamalar/env)."""
    from django.conf import settings
    from django.utils import timezone

    _validate_certificate_file(file)
    auto = getattr(settings, 'CERTIFICATES_AUTO_VERIFY', True)
    certificate = TeacherCertificate.objects.create(
        teacher=teacher, file=file, title=title, issuer=issuer, issued_year=issued_year,
        **({'status': TeacherCertificate.Status.VERIFIED, 'verified_at': timezone.now()} if auto else {}),
    )
    if auto:
        return certificate
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True):
        try:
            send_notification(
                sender=teacher, description=lambda: _("Yangi sertifikat tekshiruvni kutmoqda: %(name)s") % {
                    'name': teacher.get_full_name() or teacher.username},
                target_type=Notification.Target.USER, user_id=admin.id, kind='certificate_pending',
                link_type='certificate', link_id=str(certificate.id),
            )
        except Exception:  # noqa: BLE001 — bildirishnoma yuklashni to'xtatmasin
            import logging
            logging.getLogger('apps').exception('certificate_pending bildirishnomasi yuborilmadi: admin %s', admin.id)
    return certificate


@transaction.atomic
def review_certificate(*, admin: User, certificate_id, verify: bool, reason: str = '', request=None) -> TeacherCertificate:
    """Admin sertifikatni tasdiqlaydi yoki rad etadi (sabab bilan); egasiga bildirishnoma boradi."""
    try:
        certificate = TeacherCertificate.objects.select_for_update(of=('self',)).select_related('teacher').get(pk=certificate_id)
    except (TeacherCertificate.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Sertifikat topilmadi.'))
    reason = limited_text(reason, 'reason', 1000)
    if not verify and not reason:
        raise ValidationError({'reason': _('Rad etish sababini yozing.')})
    decision = (TeacherCertificate.Status.VERIFIED if verify else TeacherCertificate.Status.REJECTED, '' if verify else reason)
    if decision == (certificate.status, certificate.reject_reason):
        return certificate  # shu qaror allaqachon berilgan: xabar takrorlanmaydi
    certificate.status, certificate.reject_reason = decision
    certificate.verified_at = timezone.now() if verify else None
    certificate.reviewed_by = admin
    certificate.save(update_fields=['status', 'reject_reason', 'verified_at', 'reviewed_by', 'updated_at'])
    audit.record(
        action='certificate.verify' if verify else 'certificate.reject', actor=admin, target=certificate,
        meta={'reason': reason} if not verify else {}, request=request,
    )

    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    text = lambda: (_('Sertifikatingiz tasdiqlandi: %(title)s') if verify else _('Sertifikatingiz rad etildi: %(title)s. Sabab: %(reason)s')) % {
        'title': certificate.title or certificate.file.name.split('/')[-1], 'reason': reason}
    transaction.on_commit(lambda: send_notification(
        sender=admin, description=text, target_type=Notification.Target.USER, user_id=certificate.teacher_id,
        kind='certificate_verified' if verify else 'certificate_rejected', link_type='certificate', link_id=str(certificate.id),
    ))
    return certificate


@transaction.atomic
def delete_certificate(*, teacher: User, certificate_id) -> None:
    try:
        certificate = TeacherCertificate.objects.get(pk=certificate_id, teacher=teacher)
    except (TeacherCertificate.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Sertifikat topilmadi.'))
    audit.record(action='certificate.delete', actor=teacher, target=certificate, meta={'title': certificate.title})
    storage, name = certificate.file.storage, certificate.file.name
    certificate.delete()
    if name:
        transaction.on_commit(lambda: storage.delete(name), robust=True)  # qator o'chmasa fayl ham qoladi


def switch_account(*, current_user: User, target_id, request=None) -> User:
    """ANIQ bog'langan boshqa rol-akkauntga (masalan o'qituvchi -> kuzatuvchi) parolsiz o'tish — joriy sessiya
    autentifikatsiyasi yetarli, chunki akkauntlar `link_group` orqali bog'langan (`selectors.linked_accounts`). Login jurnaliga ham yoziladi —
    shundan keyingi "yangi qurilma/IP" solishtiruvlari to'g'ri ishlashi uchun."""
    from . import selectors

    if not selectors.linked_accounts(current_user).filter(pk=target_id).exists():
        raise PermissionDenied(_("Bu akkaunt sizga bog'lanmagan."))
    try:
        target = User.objects.get(pk=target_id, is_active=True)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Akkaunt topilmadi.'))
    if target.two_factor_enabled:  # 2FA li akkauntga o'tishda ham SMS kod: view `two_factor_challenge` qaytaradi
        return target
    audit.record(
        action='auth.switch', actor=current_user, target=target,
        meta={'from_user_id': str(current_user.pk)}, request=request,
    )
    record_login(user=target, request=request)
    return target


_SELF_SERVICE_ROLES = (User.Role.TEACHER, User.Role.PARENT, User.Role.STUDENT)
LINK_FAIL_LIMIT = 5  # parol bilan bog'lashda ketma-ket xato — keyin LINK_FAIL_WINDOW soniya kutiladi
LINK_FAIL_WINDOW = 15 * 60


class AccountExists(APIException):
    """Shu telefon raqamida o'sha rol akkaunti bor, lekin joriy akkauntga bog'lanmagan — parol bilan bog'lash kerak."""

    status_code = 409
    default_code = 'account_exists'
    default_detail = _("Bu rolda akkaunt bor. Bog'lash uchun uning parolini kiriting.")


class TwoFactorLinkBlocked(APIException):
    status_code = 400
    default_code = 'two_factor_enabled'
    default_detail = _("Bu akkauntda ikki bosqichli himoya yoqilgan, uni parol bilan bog'lab bo'lmaydi.")


def _generate_unique_username(base: str) -> str:
    base = (base or 'user')[:140].lower()
    candidate = base
    suffix = 1
    while User.objects.filter(username__iexact=candidate).exists():
        suffix += 1
        candidate = f'{base}{suffix}'
    return candidate


def _link_accounts(first: User, second: User) -> uuid.UUID:
    """Ikki akkauntni (va ularning bog'langan guruhlarini) bitta `link_group` ga birlashtiradi."""
    group = first.link_group or second.link_group or uuid.uuid4()
    old_groups = {g for g in (first.link_group, second.link_group) if g and g != group}
    User.objects.filter(pk__in=[first.pk, second.pk]).update(link_group=group)
    if old_groups:
        User.objects.filter(link_group__in=old_groups).update(link_group=group)
    first.link_group = second.link_group = group
    return group


def _same_person(user: User, other: User) -> bool:
    """Bog'langan guruhdagi `other` — shu odamning o'z rol-akkaunti (telefon raqami yoki tasdiqlangan emaili bir xil)."""
    from apps.core.sms import normalize_phone

    phone = normalize_phone(user.phone or '')
    if phone and normalize_phone(other.phone or '') == phone:
        return True
    email = (user.email or '').strip().lower()
    return bool(email and user.email_verified and other.email_verified and (other.email or '').strip().lower() == email)


def _dissolve_lonely_groups(groups) -> None:
    """Bitta a'zosi qolgan guruh — bog'lanish emas: `link_group` tozalanadi."""
    from django.db.models import Count

    lonely = (User.objects.filter(link_group__in=[g for g in groups if g]).values('link_group')
              .annotate(n=Count('id')).filter(n=1).values_list('link_group', flat=True))
    User.objects.filter(link_group__in=list(lonely)).update(link_group=None)


def detach_foreign_links(users, *, request=None) -> int:
    """`users` (bitta odamning akkauntlari) guruhidan shu odamniki bo'lmagan akkauntlarni ajratadi: parol tiklanganda,
    o'zgartirilganda, 2FA yoqilganda va "boshqa seanslardan chiqish"da. Ajratilganlar o'zaro bog'langan holda qoladi
    (begona odamning o'z rol-akkauntlari). Qaytaradi: ajratilganlar soni (2026-12-06 audit)."""
    users = [u for u in users if u.link_group]
    if not users:
        return 0
    groups = {u.link_group for u in users}
    keep = {u.pk for u in users}
    members = list(User.objects.filter(link_group__in=groups).exclude(pk__in=keep))
    foreign = [m for m in members if not any(_same_person(u, m) for u in users)]
    if not foreign:
        return 0
    with transaction.atomic():
        User.objects.filter(pk__in=[m.pk for m in foreign]).update(link_group=uuid.uuid4() if len(foreign) > 1 else None)
        _dissolve_lonely_groups(groups)
        for member in foreign:
            audit.record(action='auth.account_unlinked', actor=users[0], target=member, meta={'reason': 'security'}, request=request)
    for u in users:
        u.refresh_from_db(fields=['link_group'])
    return len(foreign)


@transaction.atomic
def unlink_account(*, current_user: User, target_id, request=None) -> None:
    """Bog'langan rol-akkauntni ajratish (`DELETE /auth/linked-accounts/<id>/`): ikkalasi bir-biriga parolsiz o'ta olmaydi."""
    from . import selectors

    target = selectors.linked_accounts(current_user).filter(pk=target_id).first() if _is_uuid(target_id) else None
    if target is None:
        raise NotFound(_('Bog\'langan akkaunt topilmadi.'))
    group = current_user.link_group
    User.objects.filter(pk=target.pk).update(link_group=None)
    _dissolve_lonely_groups([group])
    current_user.refresh_from_db(fields=['link_group'])
    audit.record(action='auth.account_unlinked', actor=current_user, target=target, request=request)


def _is_uuid(value) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


@transaction.atomic
def switch_or_provision_role(*, current_user: User, role: str, request=None) -> User:
    """Boshqa rolga (masalan o'qituvchi -> kuzatuvchi) parolsiz o'tish — faqat joriy akkauntga ANIQ bog'langan
    akkauntga (`link_group`). Bog'langan akkaunt bo'lmasa va shu telefon raqamida o'sha rol ham bo'lmasa,
    ro'yxatdan o'tishsiz avtomatik yaratiladi va bog'lanadi. Shu raqamda o'sha rol boshqa (bog'lanmagan)
    akkaunt sifatida bor bo'lsa — o'tkazilmaydi: `409 account_exists`, uni `POST /auth/account-links/` bilan
    parolini kiritib bog'lash kerak (telefon raqami tasdiqlanmagani uchun bu begona akkauntni egallashdan himoya).

    O'zi o'quvchi bo'lib ro'yxatdan o'tgan, boshqa akkaunti yo'q kishi yangi rol ocha olmaydi (2026-11-12)."""
    if role not in _SELF_SERVICE_ROLES:
        raise ValidationError({'role': _("Noto'g'ri rol.")})
    if role == current_user.role:
        raise ValidationError({'role': _('Siz allaqachon shu roldasiz.')})
    verified_email = (current_user.email or '').strip() if (current_user.email_verified or current_user.email_exempt) else ''
    from . import selectors as _sel

    if not _sel.has_switch_contact(current_user):
        raise ValidationError({'role': _("Rol almashtirish uchun avval emailingizni tasdiqlang yoki telefon raqamingizni kiriting.")})
    # shu odamning so'rovlari navbatga turadi va bog'lanish qayta o'qiladi: tugma ikki marta bosilsa ikkita akkaunt ochilmasin
    current_user.link_group = User.objects.select_for_update(no_key=True).values_list('link_group', flat=True).get(pk=current_user.pk)

    from . import selectors

    if current_user.role == User.Role.STUDENT and not selectors.linked_accounts(current_user).exists():
        raise PermissionDenied(_("O'quvchi hisobidan boshqa rolga o'tib bo'lmaydi."))

    target = selectors.linked_accounts(current_user).filter(role=role).first()
    auto_provisioned = False
    if target is None:
        if current_user.link_group and User.objects.filter(link_group=current_user.link_group, role=role, is_active=False).exists():
            raise PermissionDenied(_('Bu akkaunt faolsizlantirilgan.'))
        stranger = None
        if current_user.phone:
            stranger = selectors.users_with_phone(current_user.phone).filter(role=role).exclude(pk=current_user.pk).first()
        if stranger is None and verified_email:  # telefonsiz (email bilan ro'yxatdan o'tgan) akkaunt: shu tasdiqlangan email bo'yicha
            stranger = User.objects.filter(email__iexact=verified_email, email_verified=True, role=role).exclude(pk=current_user.pk).first()
        if stranger is not None:
            if not stranger.is_active:
                raise PermissionDenied(_('Bu akkaunt faolsizlantirilgan.'))
            raise AccountExists({
                'detail': AccountExists.default_detail,
                'account': {'id': str(stranger.pk), 'username': stranger.username, 'role': stranger.role},
            })
        target = User(
            username=_generate_unique_username(f'{current_user.username}_{role}'),
            role=role,
            phone=current_user.phone,
            phone_verified=current_user.phone_verified,  # o'sha odamning o'sha raqami
            phone_verified_at=current_user.phone_verified_at,
            email=current_user.email if verified_email else '',
            email_verified=current_user.email_verified if verified_email else False,
            email_exempt=current_user.email_exempt if verified_email else False,
            first_name=current_user.first_name,
            last_name=current_user.last_name,
        )
        # Bitta odamning rol-akkaunti: parol manba akkauntnikidek (xesh nusxalanadi). Oldin tasodifiy parol qo'yilardi va uni hech kim
        # bilmasdi: "Parolni o'zgartirish" doim "Joriy parol noto'g'ri" berardi, login-parol bilan kirib ham bo'lmasdi (2026-11-18).
        target.password = current_user.password
        target.save()
        _link_accounts(current_user, target)
        auto_provisioned = True
        audit.record(
            action='auth.role_auto_provisioned', actor=current_user, target=target,
            meta={'role': role}, request=request,
        )

    if target.two_factor_enabled:  # view `two_factor_challenge` qaytaradi
        return target
    audit.record(
        action='auth.switch', actor=current_user, target=target,
        meta={'from_user_id': str(current_user.pk), 'auto_provisioned': auto_provisioned},
        request=request,
    )
    record_login(user=target, request=request)
    return target


def link_account_with_password(*, current_user: User, username: str, password: str, request=None) -> User:
    """Boshqa rol-akkauntni UNING PAROLINI kiritib joriy akkauntga bog'laydi (shundan keyin parolsiz o'tiladi).
    Xato bo'lsa — bir xil umumiy xabar (login mavjudligi oshkor bo'lmasin); ketma-ket 5 xatodan keyin vaqtincha bloklanadi."""
    from django.core.cache import cache

    if current_user.role not in _SELF_SERVICE_ROLES:
        raise PermissionDenied(_("Bu akkauntni bog'lab bo'lmaydi."))

    fail_key = f'account-link-fail:{current_user.pk}'
    if cache.get(fail_key, 0) >= LINK_FAIL_LIMIT:
        raise Throttled(wait=LINK_FAIL_WINDOW)

    username = clean_text(username, 'username')
    target_key = account_fail_key(username)  # ko'p akkauntdan bitta nishonga taxmin qilib bo'lmasin
    if cache.get(target_key, 0) >= ACCOUNT_FAIL_LIMIT:
        raise Throttled(wait=ACCOUNT_FAIL_WINDOW)
    target = account_by_username(username, password)
    if target is None or not target.is_active or not target.check_password(password or ''):
        count_failure(fail_key, LINK_FAIL_WINDOW)
        count_failure(target_key, ACCOUNT_FAIL_WINDOW)
        raise ValidationError({'password': _("Login yoki parol noto'g'ri.")})
    cache.delete_many([fail_key, target_key])

    if target.pk == current_user.pk:
        raise ValidationError({'username': _("Bu sizning joriy akkauntingiz.")})
    if target.role not in _SELF_SERVICE_ROLES:
        raise ValidationError({'username': _("Bu akkauntni bog'lab bo'lmaydi.")})
    if target.two_factor_enabled:
        raise TwoFactorLinkBlocked()
    if target.link_group and target.link_group == current_user.link_group:
        raise ValidationError({'username': _("Bu akkaunt allaqachon bog'langan.")})

    roles = {current_user.role, *User.objects.filter(link_group=current_user.link_group).values_list('role', flat=True)} \
        if current_user.link_group else {current_user.role}
    target_roles = {target.role, *User.objects.filter(link_group=target.link_group).values_list('role', flat=True)} \
        if target.link_group else {target.role}
    if roles & target_roles:
        raise ValidationError({'username': _("Bu rolda akkaunt allaqachon bog'langan.")})

    with transaction.atomic():
        _link_accounts(current_user, target)
    audit.record(
        action='auth.account_linked', actor=current_user, target=target,
        meta={'from_user_id': str(current_user.pk)}, request=request,
    )
    return target


def logout(*, user: User, refresh_token: str | None = None, device_id: str | None = None, sid: str | None = None, request=None) -> None:
    """Chiqish — berilgan refresh token bekor qilinadi (blacklist), qayta
    ishlatib bo'lmaydi. Access token o'z muddati tugaguncha amal qiladi
    (JWT'ning odatiy xatti-harakati); boshqa qurilmalardagi sessiyalarga
    ta'sir qilmaydi. `device_id` berilsa — mobil push qurilma yozuvi ham
    o'chiriladi (chiqib ketgan foydalanuvchiga push kelib turmasin;
    PUSH-BACKEND.md 2.2 — `push/device/` DELETE'ga qo'shimcha himoya)."""
    if refresh_token:
        from . import sessions

        sessions.revoke_by_token(refresh_token)
        from rest_framework_simplejwt.exceptions import TokenError
        from rest_framework_simplejwt.tokens import RefreshToken

        try:
            RefreshToken(refresh_token).blacklist()
        except TokenError:  # token allaqachon yaroqsiz/eskirgan — bekor qiladigan narsa yo'q
            pass
        except Exception:  # noqa: BLE001 — chiqish baribir davom etadi, lekin token blacklist'ga tushmagani ko'rinsin
            import logging
            logging.getLogger('apps').exception('logout: refresh token blacklist qilinmadi (user %s)', user.pk)

    if sid:  # so'rovdagi access tokenning seansi: refresh berilmagan yoki eskirgan (aylantirilgan) bo'lsa ham chiqish seansni yopadi
        from . import sessions

        sessions.revoke_by_sid(user, sid)

    if device_id:
        from apps.notifications.services import remove_push_device
        remove_push_device(user=user, device_id=device_id)

    audit.record(action='auth.logout', actor=user, target=user, request=request)
