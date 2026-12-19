"""Xato yozilgan emailni kod yuborishdan OLDIN aniqlash (2026-12-19).

Foydalanuvchi `ali@gmial.com` deb yozsa, xat hech qachon kelmaydi va u sababini bilmay kod kutib qoladi. Tekshiruvlar:
  1. yozuv shakli (`@` yo'q, vergul, `@gmail` ...);
  2. mashhur pochtalarning taniqli xato yozuvlari (`gmial.com` -> `gmail.com`);
  3. Gmail qoidalari (nomi kamida 6 ta harf yoki raqam, faqat harf, raqam va nuqta);
  4. domen bormi va xat qabul qiladimi (DNS: MX, bo'lmasa A/AAAA). DNS javob bermasa — email TO'G'RI deb olinadi.

Pochta qutisining o'zi (`mavjud-emas-123@gmail.com`) bu yerda bilinmaydi: pochta serverlari buni tashqariga aytmaydi. Agar SMTP
server yuborish paytida "bunday quti yo'q" desa — `mailer.EmailRejected`.
"""
import difflib
import logging
import re

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

logger = logging.getLogger('apps')

POPULAR = (
    'gmail.com', 'mail.ru', 'yandex.ru', 'yandex.com', 'yahoo.com', 'outlook.com', 'hotmail.com', 'icloud.com',
    'bk.ru', 'inbox.ru', 'list.ru', 'umail.uz',
)
# Faqat aniq xatolar: haqiqiy pochta domenlari (ymail.com, email.com, mail.com ...) bu yerga qo'shilmaydi
TYPOS = {
    **dict.fromkeys((
        'gmial.com', 'gmai.com', 'gmal.com', 'gmil.com', 'gamil.com', 'gnail.com', 'gmaill.com', 'ggmail.com', 'gmaul.com',
        'gmeil.com', 'gmali.com', 'gmsil.com', 'gimail.com', 'gmael.com', 'gmaii.com', 'gmall.com', 'gmaio.com',
        'gmail.co', 'gmail.cm', 'gmail.om', 'gmail.con', 'gmail.cmo', 'gmail.comm', 'gmail.vom', 'gmail.xom', 'gmail.coom',
        'gmail.ocm', 'gmail.cim', 'gmail.com.com',
    ), 'gmail.com'),
    **dict.fromkeys(('mail.ry', 'mail.tu', 'maill.ru', 'mial.ru', 'meil.ru'), 'mail.ru'),
    **dict.fromkeys(('yandeks.ru', 'yndex.ru', 'yandx.ru', 'yadex.ru', 'yandex.ry'), 'yandex.ru'),
    **dict.fromkeys(('yaho.com', 'yahooo.com', 'yhoo.com', 'yahoo.con'), 'yahoo.com'),
    **dict.fromkeys(('outlok.com', 'outloook.com', 'outlook.con'), 'outlook.com'),
    **dict.fromkeys(('hotmial.com', 'hotmai.com', 'hotmal.com', 'hotmail.con'), 'hotmail.com'),
    **dict.fromkeys(('iclod.com', 'icloud.con', 'icoud.com', 'iclould.com'), 'icloud.com'),
}
GMAIL = ('gmail.com', 'googlemail.com')
DNS_SECONDS = 3


class InvalidEmail(ValidationError):
    """`400 email_invalid`: `details = {email: [matn], suggestion?: "to'g'ri ko'rinishi"}`."""

    default_code = 'email_invalid'

    def __init__(self, message, suggestion: str | None = None):
        detail = {'email': [message]}
        if suggestion:
            detail['suggestion'] = suggestion
        super().__init__(detail)


def _looks_like(domain: str) -> str | None:
    if domain in TYPOS:
        return TYPOS[domain]
    for popular in POPULAR:  # `@gmail` — oxiri yozilmagan
        if domain == popular.rsplit('.', 1)[0]:
            return popular
    close = difflib.get_close_matches(domain, POPULAR, n=1, cutoff=0.8)
    return close[0] if close and close[0] != domain else None


def _suggest(value: str) -> str | None:
    """Ehtimoliy to'g'ri manzil (`ali@gmial.com` -> `ali@gmail.com`) yoki `None`."""
    fixed = re.sub(r'\s+', '', value).replace(',', '.').rstrip('.')
    local, at, domain = fixed.rpartition('@')
    if not at:
        return None
    candidate = f'{local}@{_looks_like(domain) or domain}'
    try:
        validate_email(candidate)
    except DjangoValidationError:
        return None
    return candidate if candidate != value else None


def _wrong(message: str, value: str) -> InvalidEmail:
    suggestion = _suggest(value)
    if suggestion:
        message = _("Email xato yozilgan. Ehtimol, %(email)s demoqchisiz?") % {'email': suggestion}
    return InvalidEmail(message, suggestion)


def domain_accepts_mail(domain: str) -> bool:
    """`False` — faqat DNS aniq "bunday domen yo'q" yoki "xat qabul qilmaydi" desa. Javob kelmasa `True` (foydalanuvchi to'silmasin)."""
    if not getattr(settings, 'EMAIL_DNS_CHECK', True):
        return True
    key = f'email-domain:{domain}'
    known = cache.get(key)
    if known is not None:
        return known
    try:
        answer = _lookup(domain)
    except Exception as exc:  # noqa: BLE001 — DNS ishlamasa (timeout, SERVFAIL) to'xtatmaymiz, keshga ham yozmaymiz
        logger.warning('email domeni tekshirilmadi (%s): %s', domain, type(exc).__name__)
        return True
    cache.set(key, answer, 24 * 3600 if answer else 600)
    return answer


def _lookup(domain: str) -> bool:
    import dns.resolver

    resolver = dns.resolver.Resolver()
    resolver.lifetime = DNS_SECONDS
    name = f'{domain}.'  # nuqta bilan: server qidiruv domenlari qo'shilmasin
    try:
        records = resolver.resolve(name, 'MX')
        return any(str(record.exchange) != '.' for record in records)  # "." — domen xat qabul qilmasligini e'lon qilgan (RFC 7505)
    except dns.resolver.NXDOMAIN:
        return False
    except dns.resolver.NoAnswer:
        pass
    for kind in ('A', 'AAAA'):  # MX yo'q bo'lsa xat domenning o'ziga boradi
        try:
            resolver.resolve(name, kind)
            return True
        except dns.resolver.NXDOMAIN:
            return False
        except dns.resolver.NoAnswer:
            continue
    return False


def check(email) -> str:
    """Tozalangan (kichik harfli) emailni qaytaradi yoki `InvalidEmail` ko'taradi."""
    value = str(email or '').strip().lower()
    if not value:
        raise InvalidEmail(_("To'g'ri email manzil kiriting."))
    try:
        if len(value) > 254:
            raise DjangoValidationError('long')
        validate_email(value)
    except DjangoValidationError:
        raise _wrong(_("To'g'ri email manzil kiriting."), value) from None
    local, _at, domain = value.rpartition('@')
    if domain in TYPOS:
        raise _wrong('', value)
    if domain in GMAIL:
        name = local.split('+', 1)[0]
        if not re.fullmatch(r'[a-z0-9.]+', name) or len(name.replace('.', '')) < 6:
            raise InvalidEmail(_("Bunday Gmail manzil bo'lmaydi: nomi kamida 6 ta harf yoki raqamdan iborat, boshqa belgilardan faqat nuqta mumkin."))
    if not domain_accepts_mail(domain):
        raise _wrong(_("Xato email: %(domain)s degan pochta mavjud emas.") % {'domain': domain}, value)
    return value
