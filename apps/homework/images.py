"""Uy vazifasi rasmlari: yuklashda qayta kodlash (JPEG, to'g'ri aylantirilgan, kichraytirilgan).

- Telefon rasmi EXIF "aylantirish" belgisi bilan saqlanadi: uni hisobga olmasak AI rasmni yonboshdan ko'radi (`open_image`).
- iPhone `.heic` — yuklashda JPEG'ga o'tkaziladi (`heic_to_jpeg`), shunda o'qituvchi brauzerda ham ocha oladi.
"""
import io

IMAGE_SIDE = 2000          # rasm uzun tomoni (px): kattasi kichraytiriladi
HEIC_EXTENSIONS = {'.heic', '.heif'}


class ImageError(Exception):
    """Rasmni o'qib bo'lmadi (buzuq fayl, qo'llab-quvvatlanmaydigan format)."""


def _register_heif() -> None:
    try:
        from pillow_heif import register_heif_opener
    except ImportError as exc:  # kutubxona o'rnatilmagan
        raise ImageError('HEIC qo\'llab-quvvatlanmaydi.') from exc
    register_heif_opener()


def open_image(data: bytes, *, heic: bool = False):
    """Baytlardan PIL rasmi; EXIF aylantirish qo'llangan. O'qib bo'lmasa `ImageError`."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        if heic:
            _register_heif()
        image = Image.open(io.BytesIO(data))
        image.load()
        return ImageOps.exif_transpose(image)
    except ImageError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageError("Rasm faylini o'qib bo'lmadi.") from exc


def to_jpeg(image, side: int = IMAGE_SIDE, quality: int = 85) -> tuple:
    """(mime, bayt): RGB JPEG, uzun tomoni `side` dan oshmaydi."""
    from PIL import Image

    if image.mode not in ('RGB', 'L'):
        if 'A' in image.getbands():  # shaffof fon qora bo'lib ketmasin
            background = Image.new('RGB', image.size, 'white')
            background.paste(image.convert('RGBA'), mask=image.convert('RGBA').split()[-1])
            image = background
        else:
            image = image.convert('RGB')
    image = image.copy()
    image.thumbnail((side, side), Image.LANCZOS)
    buffer = io.BytesIO()
    image.convert('RGB').save(buffer, 'JPEG', quality=quality)
    return 'image/jpeg', buffer.getvalue()


def heic_to_jpeg(data: bytes) -> bytes:
    """iPhone rasmi (HEIC/HEIF) -> JPEG (yuklash uchun, sifat yuqori). O'qib bo'lmasa `ImageError`."""
    return to_jpeg(open_image(data, heic=True), side=6000, quality=90)[1]
