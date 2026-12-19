"""Email yuborish (tasdiqlash kodi, bildirishnoma xatlari). SMTP `EMAIL_HOST` va hamkasblari orqali sozlanadi.

`EMAIL_HOST` bo'sh bo'lsa email ULANMAGAN: `send_email` 503 (`email_not_configured`) beradi — kod yuborilgan deb yolg'on
aytilmaydi. Testlarda Django o'zining xotira backend'idan foydalanadi (`django.core.mail.outbox`).
"""
import logging
import re
import smtplib

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException

logger = logging.getLogger('apps')


class EmailNotConfigured(APIException):
    status_code = 503
    default_code = 'email_not_configured'
    default_detail = _("Email xizmati hali ulanmagan. Keyinroq urinib ko'ring yoki administrator bilan bog'laning.")


class EmailFailed(APIException):
    status_code = 502
    default_code = 'email_failed'
    default_detail = _("Xat yuborib bo'lmadi. Birozdan keyin qayta urinib ko'ring.")


class EmailRejected(APIException):
    """Pochta serveri aynan shu manzilni rad etdi (bunday quti yo'q) — foydalanuvchi emailni tuzatishi kerak."""

    status_code = 400
    default_code = 'email_invalid'

    def __init__(self):
        super().__init__({'email': [_("Xato email: bunday pochta manzili mavjud emas.")]})


# Faqat "manzil yo'q" kodlari: 550 ning o'zi yetarli emas (kunlik limit, spam, ruxsat ham 550 bilan keladi)
_NO_MAILBOX = re.compile(r'\b5\.1\.(?:1|2|3|10)\b')


def _no_mailbox(exc: smtplib.SMTPRecipientsRefused) -> bool:
    def text(reply):
        return reply.decode('utf-8', 'replace') if isinstance(reply, bytes) else str(reply)

    return any(_NO_MAILBOX.search(text(reply)) for _code, reply in exc.recipients.values())


def configured() -> bool:
    return bool(getattr(settings, 'EMAIL_HOST', '')) or 'locmem' in getattr(settings, 'EMAIL_BACKEND', '')


def send_email(to: str, subject: str, body: str, html: str | None = None) -> None:
    """Bitta manzilga xat: `body` — oddiy matn (HTML ko'rsatmaydigan dasturlar uchun), `html` berilsa — chiroyli varianti ham.
    Ulanmagan — `EmailNotConfigured`; SMTP xatosi — `EmailFailed`."""
    if not configured():
        raise EmailNotConfigured()
    try:
        message = EmailMultiAlternatives(subject, body, settings.DEFAULT_FROM_EMAIL, [to])
        if html:
            message.attach_alternative(html, 'text/html')
        message.send(fail_silently=False)
    except smtplib.SMTPRecipientsRefused as exc:
        logger.warning('Xat manzili rad etildi (%s)', exc.recipients)
        raise (EmailRejected() if _no_mailbox(exc) else EmailFailed()) from None
    except Exception:  # noqa: BLE001 — tarmoq/SMTP xatosi mijozga ichki tafsilotsiz
        logger.exception('Xat yuborilmadi (%s)', to)
        raise EmailFailed() from None


# Har maqsad uchun xat matni: (sarlavha, kirish matni). `{n}` — kod xonalari soni.
_CODE_COPY = {
    'register-email': ("YolUp'ga xush kelibsiz!", "Ro'yxatdan o'tishni yakunlash uchun quyidagi {n} xonali tasdiqlash kodini kiriting."),
    'email-verify': ('Emailingizni tasdiqlang', "Email manzilingizni tasdiqlash uchun quyidagi {n} xonali kodni kiriting."),
    'email-change': ('Yangi emailni tasdiqlang', "Yangi email manzilingizni tasdiqlash uchun quyidagi {n} xonali kodni kiriting."),
    'pwreset-email': ('Parolni tiklash', "YolUp hisobingiz parolini tiklash uchun quyidagi {n} xonali tasdiqlash kodini kiriting."),
}
_DEFAULT_COPY = ('Darsga qaytishingizdan xursandmiz!', "YolUp hisobingizga kirish uchun quyidagi {n} xonali tasdiqlash kodini kiriting.")


def code_email(code: str, *, purpose: str = '', minutes: int = 5) -> tuple:
    """(mavzu, oddiy matn, HTML) — tasdiqlash kodi xati (hamma email kodlari shu orqali). `purpose` — OTP `scope`.
    Kod mavzuning boshida: Gmail/iPhone undan o'zining "Kodni nusxalash" tugmasini chiqaradi; xatda kod bitta belgilanadigan matn."""
    from django.template.loader import render_to_string
    from django.utils import timezone

    title, lead = _CODE_COPY.get(purpose, _DEFAULT_COPY)
    lead = lead.format(n=len(code))
    subject = f'{code} — YolUp tasdiqlash kodi'
    text = f'{title}\n\n{lead}\n\nTasdiqlash kodingiz: {code}\n\nKod {minutes} daqiqa amal qiladi. Uni hech kimga bermang.\n\n— YolUp'
    html = render_to_string('emails/code.html', {
        'subject': subject, 'title': title, 'lead': lead, 'code': code,
        'minutes': minutes, 'preheader': f'Tasdiqlash kodingiz: {code}', 'year': timezone.now().year,
        'logo_url': getattr(settings, 'EMAIL_LOGO_URL', ''),
    })
    return subject, text, html
