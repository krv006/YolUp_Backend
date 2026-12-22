"""Yuklanadigan fayllar uchun taxmin qilib bo'lmaydigan (uuid) nomlar.

Nega: `/media/` Caddy orqali ochiq tarqatiladi, asl fayl nomi (`IMG_1234.jpg`)
esa taxmin qilinadi. Nomni tasodifiy qilish — yangi fayllarni topib bo'lmaydigan
qiladi. Asl nom DB'da alohida maydonda saqlanadi (`Submission.original_name`,
`Assignment.attachment_name`) va yuklab olishda shu ishlatiladi. Kengaytma
saqlanadi (AI tekshiruv turni shundan aniqlaydi).
"""
import os
import re
import uuid
from urllib.parse import unquote

from django.utils import timezone


def _random_name(filename: str) -> str:
    return f'{uuid.uuid4().hex}{os.path.splitext(filename or "")[1].lower()}'


def original_file_name(name, default: str = 'fayl') -> str:
    """Bazada saqlanadigan va foydalanuvchiga ko'rinadigan asl nom. Ba'zi telefonlar nomni foizli kodda yuboradi
    (`KATALOG%201.pdf`): u o'qiladigan ko'rinishga qaytariladi. Yo'l va boshqaruv belgilari olib tashlanadi."""
    name = name or ''
    if re.search(r'%[0-9A-Fa-f]{2}', name):
        try:
            name = unquote(name, errors='strict')
        except UnicodeDecodeError:
            pass
    name = re.sub(r'[\x00-\x1f\x7f]', '', re.split(r'[\\/]', name)[-1]).strip()
    stem, suffix = os.path.splitext(name)
    return f'{stem[:255 - len(suffix)]}{suffix}' if stem and len(suffix) < 50 else (name[:255] or default)


def open_stored(source):
    """Saqlangan faylni (`FieldFile` yoki yo'l) o'qish uchun ochadi. Diskda yo'q bo'lsa 404 (`FileNotFoundError` 500 bo'lardi)."""
    from django.utils.translation import gettext as _
    from rest_framework.exceptions import NotFound

    try:
        return source.open('rb') if hasattr(source, 'open') and not isinstance(source, os.PathLike) else open(source, 'rb')
    except FileNotFoundError:
        raise NotFound(_('Fayl serverda topilmadi.')) from None


def _dated(prefix: str, filename: str) -> str:
    return f'{prefix}/{timezone.now():%Y/%m}/{_random_name(filename)}'


def homework_submission_path(instance, filename: str) -> str:
    return _dated('homework', filename)


def homework_task_path(instance, filename: str) -> str:
    return _dated('homework/tasks', filename)


def certificate_path(instance, filename: str) -> str:
    return _dated('certificates', filename)


def ai_quiz_source_path(instance, filename: str) -> str:
    return _dated('ai_quiz_sources', filename)


def material_path(instance, filename: str) -> str:
    return _dated('materials', filename)


def chat_file_path(instance, filename: str) -> str:
    # Asl nom `Message.file_name` / `MessageAttachment.name` da saqlanadi; diskdagi nom taxmin qilinmasin
    return _dated('chat_files', filename)


PICTURE_FORMATS = ('JPEG', 'MPO', 'PNG', 'WEBP')  # MPO — ba'zi telefon kameralari (Samsung, iPhone) beradigan .jpg


def check_picture(value, max_mb: int):
    """Avatar/guruh rasmi: JPEG, PNG yoki WebP, ko'pi bilan `max_mb` MB. Bo'sh qiymat — rasmni o'chirish, o'zgarishsiz qaytadi."""
    from django.utils.translation import gettext as _
    from PIL import Image
    from rest_framework.serializers import ValidationError

    if not value:
        return value
    if value.size > max_mb * 1024 * 1024:
        raise ValidationError(_('Rasm %(mb)s MB dan katta.') % {'mb': max_mb})
    try:
        value.seek(0)
        fmt = Image.open(value).format
    except Exception:  # noqa: BLE001
        raise ValidationError(_('Rasm fayli buzilgan.')) from None
    finally:
        value.seek(0)
    if fmt not in PICTURE_FORMATS:
        raise ValidationError(_('Faqat JPEG, PNG yoki WebP rasm.'))
    return value
