"""Son, sana va id ro'yxatlari uchun umumiy chegaralar.

Forma "44444444" yoki "9999-yil" kabi mantiqsiz qiymat yuborsa, xato shu maydon bo'yicha 400 bo'lib qaytadi: aks holda qiymat
bazaga tushadi (test hech qachon tugamaydi) yoki butun son/sana chegarasidan oshib 500 beradi."""
import uuid
from datetime import datetime, timedelta

from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

from .text import clean_text

# Kelajakka rejalashtirish chegarasi: dars, imtihon, muddat, ovozli xona
MAX_AHEAD_DAYS = 2 * 365
MAX_BEHIND_DAYS = 2 * 365

MAX_NOTE = 5000  # izoh, tavsif kabi erkin matnlar


def clean_int(value, field: str, *, low: int, high: int, default=None):
    """Butun son `low..high` oralig'ida; bo'sh qiymat -> `default`. Boshqa tur yoki oraliqdan tashqari — 400."""
    if value in (None, ''):
        return default
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValidationError({field: _("Butun son bo'lishi kerak.")})
    try:
        number = int(value)
    except ValueError:
        raise ValidationError({field: _("Butun son bo'lishi kerak.")}) from None
    if not low <= number <= high:
        raise ValidationError({field: _("%(low)s dan %(high)s gacha bo'lishi kerak.") % {'low': low, 'high': high}})
    return number


def check_ahead(moment, field: str = 'detail', *, days: int = MAX_AHEAD_DAYS, current=None):
    """Sana/vaqt `days` kundan uzoq kelajakda yoki ikki yildan eski bo'lmasin. `current` — bazadagi qiymat: forma uni
    o'zgartirmay (ko'pincha soniyasiz) qaytargan bo'lsa tekshirilmaydi, aks holda eski yozuvni tahrirlab bo'lmasdi."""
    if moment is None or same_minute(moment, current):
        return moment
    latest, earliest = timezone.now() + timedelta(days=days), timezone.now() - timedelta(days=MAX_BEHIND_DAYS)
    if not isinstance(moment, datetime):
        latest, earliest = latest.date(), earliest.date()
    if moment > latest:
        raise ValidationError({field: _("Sana juda uzoq kelajakda: ko'pi bilan %(date)s.") % {'date': latest.strftime('%d.%m.%Y')}})
    if moment < earliest:
        raise ValidationError({field: _("Sana juda eski: kamida %(date)s bo'lsin.") % {'date': earliest.strftime('%d.%m.%Y')}})
    return moment


def same_minute(first, second) -> bool:
    if not isinstance(first, datetime) or not isinstance(second, datetime):
        return False
    return abs(first - second) < timedelta(minutes=1)


def limited_text(value, field: str, limit: int = MAX_NOTE) -> str:
    """`clean_text` + uzunlik chegarasi (jim qirqilmaydi: foydalanuvchi yozgani yo'qolganini bilmay qolmasin)."""
    text = clean_text(value, field)
    if len(text) > limit:
        raise ValidationError({field: _("Matn juda uzun: ko'pi bilan %(n)s belgi.") % {'n': limit}})
    return text


def clean_uuid_list(value, field: str, *, limit: int = 500) -> list:
    """UUID'lar ro'yxati (takrorlari olib tashlanadi). Bo'sh, ro'yxat emas yoki noto'g'ri id — 400."""
    if not isinstance(value, list) or not value:
        raise ValidationError({field: _("Kamida bitta id bo'lgan ro'yxat yuboring.")})
    if len(value) > limit:
        raise ValidationError({field: _("Bir so'rovda ko'pi bilan %(n)s ta.") % {'n': limit}})
    try:
        return list(dict.fromkeys(uuid.UUID(item) if isinstance(item, str) else uuid.UUID(None) for item in value))
    except (ValueError, TypeError):
        raise ValidationError({field: _("Ro'yxatda noto'g'ri id bor.")}) from None
