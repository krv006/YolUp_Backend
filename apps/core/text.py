"""Kirish ma'lumotlari yordamchilari: matn va vaqt."""
from datetime import datetime

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError


def clean_text(value, field: str = 'detail') -> str:
    """So'rovdan kelgan matn: `None` bo'sh matn, son matnga aylanadi, chetidagi bo'shliqlar olinadi. Boshqa tur
    (obyekt, ro'yxat, true/false) — shu maydon bo'yicha 400 (aks holda `.strip()` 500 berardi)."""
    if value is None:
        return ''
    if isinstance(value, bool) or isinstance(value, (dict, list, tuple, set)):
        raise ValidationError({field: _("Matn bo'lishi kerak.")})
    return str(value).replace('\x00', '').strip()  # NUL belgisini Postgres matn maydoniga yozmaydi


def parse_moment(value, field: str = 'detail', *, tz=None):
    """ISO vaqt -> aware datetime; bo'sh qiymat -> None. Noto'g'ri ko'rinish, mavjud bo'lmagan sana yoki boshqa tur — 400."""
    if value in (None, ''):
        return None
    if not isinstance(value, datetime):
        try:
            value = parse_datetime(value) if isinstance(value, str) else None
        except ValueError:  # ko'rinishi to'g'ri, lekin bunday sana yo'q (2026-13-40)
            value = None
        if value is None:
            raise ValidationError({field: _("Vaqt formati noto'g'ri.")})
    try:
        return timezone.make_aware(value, tz) if timezone.is_naive(value) else value
    except (ValueError, OverflowError):
        raise ValidationError({field: _("Vaqt formati noto'g'ri.")}) from None


def search_term(q) -> str:
    """Odam qidiruvi uchun so'rov: bo'shliqlar va boshidagi `@` olib tashlanadi (loginni `@ali` ko'rinishida yozish odat)."""
    return clean_text(q, 'q').lstrip('@').strip()
