"""Bir martalik kodlar (parolni tiklash, 2FA) — cache'da, kod o'zi emas HASHI saqlanadi.

Qoidalar: kod 5 xonali, 300 soniya (5 daqiqa) amal qiladi, har telefonga 45 soniyada bir marta (`retry_after`) va kuniga ko'pi bilan
10 marta yuboriladi; noto'g'ri kiritish 5 martadan keyin kodni bekor qiladi.
"""
import hashlib
import hmac
import secrets
import time

from django.conf import settings
from django.core.cache import cache
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import Throttled, ValidationError

from apps.core import background, mailer, sms

CODE_TTL = 300
RETRY_AFTER = 45
DAILY_LIMIT = 10
MAX_ATTEMPTS = 5


def _digest(scope: str, code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f'{scope}:{code}'.encode(), hashlib.sha256).hexdigest()


def _issue(*, scope: str, norm: str, payload, deliver) -> dict:
    """Umumiy qism: sovitish va kunlik cheklov, so'ng `deliver(code)` bilan yuborish (yuborilmasa — hisoblagich kuymaydi)."""
    now = time.time()
    cool_key = f'otp:cool:{scope}:{norm}'
    last = cache.get(cool_key)
    if last and now - last < RETRY_AFTER:
        raise Throttled(wait=RETRY_AFTER - int(now - last))
    day_key = f'otp:day:{scope}:{norm}'
    cache.add(day_key, 0, 24 * 3600)
    try:
        used = cache.incr(day_key)
    except ValueError:
        used = 1
    if used > DAILY_LIMIT:
        raise Throttled(wait=3600, detail=str(_("Bugun juda ko'p kod so'raldi. Ertaga urinib ko'ring.")))
    code = f'{secrets.randbelow(100000):05d}'
    try:
        deliver(code)
    except Exception:  # yuborilmadi (503/502): foydalanuvchi kod olmagan, kunlik chegarasi kamaymasin
        try:
            cache.decr(day_key)
        except ValueError:
            pass
        raise
    cache.set(cool_key, now, RETRY_AFTER)
    cache.set(
        f'otp:code:{scope}:{norm}',
        {'hash': _digest(scope, code), 'payload': payload or {}, 'exp': now + CODE_TTL}, CODE_TTL,
    )
    cache.delete(f'otp:code:{scope}:{norm}:n')  # yangi kod — urinishlar hisobi noldan
    return {'sent': True, 'expires_in': CODE_TTL, 'retry_after': RETRY_AFTER}


def issue(*, scope: str, phone: str, payload: dict | None = None) -> dict:
    """Yangi kod yaratib SMS yuboradi. Qaytaradi: `{sent, expires_in, retry_after}`. Juda tez/ko'p so'ralsa — 429."""
    return _issue(
        scope=scope, norm=sms.normalize_phone(phone), payload=payload,
        deliver=lambda code: sms.send_sms(phone, sms.code_text(code)),
    )


def _email_key(email: str) -> str:
    return (email or '').strip().lower()


def issue_email(*, scope: str, email: str, payload: dict | None = None, silent: bool = False, in_background: bool = False) -> dict:
    """`issue` bilan bir xil qoidalar, faqat kod emailga yuboriladi. `silent=True` — xat YUBORILMAYDI, lekin sovitish/kunlik cheklov
    va javob xuddi haqiqiydek (akkaunt bor-yo'qligini bildirmaslik uchun: parolni tiklashda noma'lum email). `in_background=True` — xat
    fonda yuboriladi: haqiqiy email (SMTP ~1 soniya) va noma'lum email (xat yo'q) javob vaqti bilan farqlanmasin; yuborilmasa xato
    mijozga chiqmaydi, faqat log'ga yoziladi."""
    address = _email_key(email)
    if silent:
        deliver = lambda code: None  # noqa: E731
    elif in_background:

        def deliver(code):
            background.run(mailer.send_email, address, *mailer.code_email(code, purpose=scope, minutes=CODE_TTL // 60))
    else:
        def deliver(code):
            mailer.send_email(address, *mailer.code_email(code, purpose=scope, minutes=CODE_TTL // 60))
    return _issue(scope=scope, norm=address, payload=payload, deliver=deliver)


def _check(*, scope: str, norm: str, code: str) -> dict:
    key = f'otp:code:{scope}:{norm}'
    entry = cache.get(key)
    bad = ValidationError({'detail': _("Kod noto'g'ri yoki muddati o'tgan")})
    if not entry:
        raise bad
    # Urinishlar alohida kalitda ATOMIK sanaladi (get -> +1 -> set emas): parallel so'rovlar chegarani aylanib o'tolmasin
    attempts_key = f'{key}:n'
    cache.add(attempts_key, 0, max(int(entry['exp'] - time.time()), 1))
    try:
        attempts = cache.incr(attempts_key)
    except ValueError:  # hisoblagich shu orada muddati tugab o'chdi
        attempts = MAX_ATTEMPTS + 1
    if attempts > MAX_ATTEMPTS:
        cache.delete_many([key, attempts_key])
        raise bad
    if not hmac.compare_digest(entry['hash'], _digest(scope, str(code or '').strip())):
        if attempts >= MAX_ATTEMPTS:
            cache.delete_many([key, attempts_key])
        raise bad
    # Bir martalik: bir vaqtda kelgan ikki to'g'ri so'rovdan faqat bittasi o'tadi
    if not cache.delete(key):
        raise bad
    cache.delete(attempts_key)
    return entry['payload']


def check(*, scope: str, phone: str, code: str) -> dict:
    """Kodni tekshiradi (bir martalik). Muvaffaqiyatda `payload` qaytadi; aks holda 400."""
    return _check(scope=scope, norm=sms.normalize_phone(phone), code=code)


def check_email(*, scope: str, email: str, code: str) -> dict:
    return _check(scope=scope, norm=_email_key(email), code=code)


# Tasdiqlash javobi yo'lda yo'qolsa (zaif tarmoq) mijoz o'sha kodni qayta yuboradi: kod bir martalik bo'lgani uchun u "muddati
# o'tgan" bo'lib chiqardi. Shuning uchun muvaffaqiyatli natija qisqa vaqt (`IDEMPOTENT_TTL`) saqlanadi va AYNAN SHU kod
# qayta kelsa o'sha natija qaytadi. Kod xeshi kalitga kiradi — noto'g'ri kod hech narsa ochmaydi.
IDEMPOTENT_TTL = 120


def _done_key(scope: str, norm: str, code: str) -> str:
    return f'otp:done:{scope}:{norm}:{_digest(scope, str(code or "").strip())}'


def recall(*, scope: str, ident: str, code: str):
    """Shu kod bilan yaqinda muvaffaqiyatli tasdiqlangan bo'lsa — o'sha natija, aks holda None. `ident` — telefon yoki email."""
    norm = _email_key(ident) if '@' in str(ident) else sms.normalize_phone(ident)
    return cache.get(_done_key(scope, norm, code))


def remember(*, scope: str, ident: str, code: str, result: dict) -> None:
    norm = _email_key(ident) if '@' in str(ident) else sms.normalize_phone(ident)
    cache.set(_done_key(scope, norm, code), result, IDEMPOTENT_TTL)
