"""Sentry (xato kuzatuvi). `SENTRY_DSN` bo'sh bo'lsa o'chiq.

Maxfiylik: so'rov tanasi, cookie, foydalanuvchi IP'si, stack o'zgaruvchilari va SQL qiymatlari yuborilmaydi; sarlavhalardan
faqat bir nechtasi qoladi; matndagi token, email va telefon o'chiriladi. Oddiy loglar (INFO, WARNING) Sentry'ga yuborilmaydi,
faqat xato yuz berganda shu jarayonning oxirgi loglari tozalangan holda qo'shiladi."""
import logging
import re

import sentry_sdk
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.logging import LoggingIntegration, ignore_logger, ignore_logger_for_events

logger = logging.getLogger('apps')

_REDACTED = '[redacted]'
_PATTERNS = (
    (re.compile(r'eyJ[\w-]+\.[\w-]+\.[\w-]+'), _REDACTED),  # JWT (kirish, LiveKit)
    (re.compile(r'(?<![\w])((?:access_|refresh_)?token|access|refresh|sig|signature|key|secret|password|code)=[^&\s"\'<>]+', re.I),
     r'\1=' + _REDACTED),
    (re.compile(r'bot\d+:[\w-]+'), 'bot' + _REDACTED),  # Telegram bot tokeni manzil ichida
    (re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+'), _REDACTED),
    (re.compile(r'\+\d{9,15}|\b998\d{9}\b'), _REDACTED),
    (re.compile(r'\bip=[^\s"\']+'), 'ip=' + _REDACTED),  # access log: mijozning manzili (IPv6 ham)
    # IPv4; `Chrome/130.0.0.0` kabi versiya (harf + `/` dan keyin) qoladi
    (re.compile(r'(?<![\w.])(?<![A-Za-z]/)(?:\d{1,3}\.){3}\d{1,3}(?![\w]|\.\d)'), _REDACTED),
)
_HEADERS = {'user-agent', 'accept-language', 'content-type', 'content-length', 'host'}
DEFAULT_TRACES_SAMPLE_RATE = 0.05


def _clean(value):
    if isinstance(value, str):
        for pattern, replacement in _PATTERNS:
            value = pattern.sub(replacement, value)
        return value
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    return value


def before_send(event, hint):
    request = event.get('request')
    if request:
        for key in ('data', 'cookies', 'env', 'query_string'):
            request.pop(key, None)
        request['headers'] = {k: v for k, v in (request.get('headers') or {}).items() if k.lower() in _HEADERS}
    # Log xatosida parametrlar alohida keladi (`?token=%s` + qiymat): yig'ilgan matnda sir bo'lsa parametrlar tashlanadi.
    # Shablon qoladi, shuning uchun Sentry'dagi guruhlash buzilmaydi.
    logentry = event.get('logentry') or {}
    formatted = logentry.get('formatted')
    if formatted and _clean(formatted) != formatted:
        logentry.pop('params', None)
    return _clean(event)


def before_breadcrumb(crumb, hint):
    return _clean(crumb)


def before_send_log(log, hint):
    """Sentry Logs (WARNING va undan yuqori): matn va har bir atributdagi sir olib tashlanadi."""
    log['body'] = _clean(log.get('body'))
    log['attributes'] = _clean(log.get('attributes') or {})
    return log


def before_send_span(span, hint):
    span['name'] = _clean(span.get('name'))
    if span.get('attributes'):
        span['attributes'] = _clean(span['attributes'])
    return span


def make_traces_sampler(rate):
    def sampler(context):
        path = (context.get('asgi_scope') or {}).get('path') or (context.get('wsgi_environ') or {}).get('PATH_INFO') or ''
        return 0 if path.startswith('/api/health') else rate

    return sampler


def _sample_rate(value) -> float:
    try:
        return min(max(float(value), 0.0), 1.0) if str(value or '').strip() else DEFAULT_TRACES_SAMPLE_RATE
    except ValueError:
        logger.warning('SENTRY_TRACES_SAMPLE_RATE son emas: tracing o\'chirildi')
        return 0.0


def init_sentry(env, **overrides) -> bool:
    """`env` — odatda `os.environ`. Yoqilsa `True`. Noto'g'ri DSN saytni to'xtatmaydi."""
    dsn = (env.get('SENTRY_DSN') or '').strip()
    if not dsn:
        return False
    environment = env.get('SENTRY_ENVIRONMENT') or ('production' if env.get('DJANGO_ENV', 'dev').lower() == 'prod' else 'development')
    try:
        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            release=env.get('SENTRY_RELEASE') or None,
            server_name=env.get('SERVER_ROLE') or 'app',  # kompyuter/konteyner nomi yuborilmaydi
            data_collection={
                'user_info': False,
                'cookies': {'mode': 'off'},
                'url_query_params': {'mode': 'off'},
                'http_bodies': [],
                'stack_frame_variables': False,
                'database_query_data': False,
            },
            max_request_body_size='never',
            before_send=before_send,
            before_breadcrumb=before_breadcrumb,
            before_send_span=before_send_span,
            before_send_log=before_send_log,
            traces_sampler=make_traces_sampler(_sample_rate(env.get('SENTRY_TRACES_SAMPLE_RATE'))),
            integrations=[
                # `level`: Sentry Logs chegarasi (SDK sukuti INFO edi); `event_level`: issue ochadigan daraja
                LoggingIntegration(level=logging.WARNING, event_level=logging.ERROR, breadcrumb_level=logging.INFO),
                DjangoIntegration(middleware_spans=False, signals_spans=False, cache_spans=False),
            ],
            **overrides,
        )
    except Exception:  # noqa: BLE001 — noto'g'ri DSN/sozlama saytni yiqitmasin
        logger.exception('Sentry ishga tushmadi')
        return False
    ignore_logger_for_events('django.security.DisallowedHost')  # botlarning begona Host'i xato emas
    # access log 500 ni ikkinchi marta (stack'siz) va o'chiq integratsiyaning 503 ini xato qilib yuborardi
    ignore_logger_for_events('apps.access')
    ignore_logger('django.security.DisallowedHost')
    ignore_logger('django.request')  # har 401/404 uchun WARNING yozadi: access log yetarli
    sentry_sdk.set_tag('server_role', env.get('SERVER_ROLE') or 'app')
    return True
