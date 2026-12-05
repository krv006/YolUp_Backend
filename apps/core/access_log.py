"""Har bir API so'rovi uchun bitta qator access log (2026-12-05): `logs/access.log`.

Format: `METHOD yo'l?so'rov STATUS ms user=<id|-> ip=<ip> page=<X-Client-Page|-> rid=<request_id>`. Sekin so'rov (`SLOW_MS` dan ko'p) — WARNING,
5xx — ERROR (errors.log ga ham tushadi), qolgani INFO. Maxfiy so'rov parametrlari (`token`, `password`, `code`...)
`***` bilan almashtiriladi; so'rov tanasi (body) yozilmaydi. Health-check va statik fayllar yozilmaydi (shovqin).
"""
import logging
import time
from urllib.parse import parse_qsl, urlencode

logger = logging.getLogger('apps.access')

SLOW_MS = 1000
SKIP_PREFIXES = ('/api/health/', '/static/', '/favicon.ico')
SECRET_PARAMS = {'token', 'access', 'refresh', 'password', 'code', 'otp', 'secret', 'key', 'signature', 'sig'}


def _client_ip(request) -> str:
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    return forwarded.split(',')[0].strip() if forwarded else request.META.get('REMOTE_ADDR', '-')


def safe_query(query_string: str) -> str:
    if not query_string:
        return ''
    pairs = [(k, '***' if k.lower() in SECRET_PARAMS else v) for k, v in parse_qsl(query_string, keep_blank_values=True)]
    return '?' + urlencode(pairs, safe='*,:/')


def _page(request) -> str:
    """Frontend `X-Client-Page` sarlavhasida sahifa nomini yuboradi (masalan `teacher/chats`): qaysi sahifa nechta
    so'rov yuborayotganini access log'dan ko'rish uchun. Qisqa va bo'shliqsiz qilib olinadi."""
    value = (request.META.get('HTTP_X_CLIENT_PAGE') or '-')[:64]
    return ''.join(ch for ch in value if ch.isprintable() and not ch.isspace()) or '-'


def _user_id(request) -> str:
    """JWT foydalanuvchisi DRF ichida aniqlanadi (`request.user` view'dan keyin to'ldiriladi)."""
    user = getattr(request, 'user', None)
    if user is not None and getattr(user, 'is_authenticated', False):
        return str(user.pk)
    return '-'


class AccessLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(SKIP_PREFIXES):
            return self.get_response(request)
        started = time.monotonic()
        response = self.get_response(request)
        try:
            self._log(request, response.status_code, (time.monotonic() - started) * 1000)
        except Exception:  # noqa: BLE001 — log yozilmasa ham javob qaytsin
            pass
        return response

    def _log(self, request, status: int, ms: float) -> None:
        level = logging.ERROR if status >= 500 else logging.WARNING if ms >= SLOW_MS else logging.INFO
        logger.log(
            level, '%s %s%s %s %dms user=%s ip=%s page=%s rid=%s%s',
            request.method, request.path, safe_query(request.META.get('QUERY_STRING', '')), status, ms,
            _user_id(request), _client_ip(request), _page(request), getattr(request, 'request_id', '-'),
            ' SLOW' if ms >= SLOW_MS else '',
        )
