"""API tanasi uchun JSON parser."""
from django.utils.translation import gettext_lazy as _
from rest_framework import parsers
from rest_framework.exceptions import ParseError

from .text import drop_half_emoji, map_text


class JSONParser(parsers.JSONParser):
    """Tana doim obyekt (`{...}`) bo'lishi kerak: hech bir endpoint ro'yxat, son yoki matn qabul qilmaydi, view'lar esa
    `request.data.get(...)` ishlatadi (ro'yxat kelsa 500 bo'lardi). `null` bo'sh tana hisoblanadi.
    Yarim kesilgan emoji hamma maydondan olib tashlanadi (xabarning qolgani saqlanadi)."""

    def parse(self, stream, media_type=None, parser_context=None):
        data = super().parse(stream, media_type=media_type, parser_context=parser_context)
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise ParseError(_("So'rov tanasi JSON obyekt bo'lishi kerak."))
        return map_text(data, drop_half_emoji)
