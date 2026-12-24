"""Faol seanslar (qurilmalar): har kirish (login / ro'yxatdan o'tish / akkaunt almashtirish) bitta `UserSession`.

Seans refresh va access tokenlarda `sid` da'vosi (claim) sifatida yuradi — token yangilanganda ham saqlanadi.
Seansni "chiqarib yuborish" = `revoked_at` qo'yish: shu seansning access tokeni darhol (cache belgisi orqali,
`SessionJWTAuthentication`), refresh tokeni esa keyingi yangilashda rad etiladi. Cache'ga belgi yozilmay qolsa ham
access token ko'pi bilan `ACTIVE_MARK_TTL` soniya ichida rad etiladi (holat bazadan qayta o'qiladi).
Eski (yangilanishdan oldingi) tokenlarda `sid` yo'q — ular keyingi yangilashda avtomatik seansga ega bo'ladi.
"""
import logging
import re

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .models import UserSession

logger = logging.getLogger('apps')

MAX_ACTIVE_SESSIONS = 20
REVOKED_MARK_TTL = 2 * 60 * 60  # access token umridan (60 daqiqa) uzunroq
ACTIVE_MARK_TTL = 60  # "seans faol" javobi shuncha soniya cache'da turadi, keyin bazadan qayta tekshiriladi


def _mark_key(sid) -> str:
    return f'session:revoked:{sid}'


def _mark_revoked(sid) -> None:
    try:
        cache.set(_mark_key(sid), 1, REVOKED_MARK_TTL)
    except Exception:  # noqa: BLE001 — seans bazada bekor qilingan; `is_revoked` uni bazadan topadi
        logger.exception("Bekor qilingan seans belgisi cache'ga yozilmadi: %s", sid)


def is_revoked(sid) -> bool:
    """Access token tekshiruvi (har so'rovda chaqiriladi): avval cache, unda javob bo'lmasa yoki cache ishlamasa — baza."""
    key = _mark_key(sid)
    try:
        mark = cache.get(key)
    except Exception:  # noqa: BLE001
        logger.warning("Seans belgisini cache'dan o'qib bo'lmadi, bazadan tekshiriladi", exc_info=True)
        mark = None
    if mark is not None:
        return bool(mark)
    revoked = UserSession.objects.filter(pk=sid, revoked_at__isnull=False).exists()
    try:  # `add`: shu orada `_mark_revoked` yozgan belgi eskirgan javob bilan ustidan yozilmasin
        cache.add(key, int(revoked), REVOKED_MARK_TTL if revoked else ACTIVE_MARK_TTL)
    except Exception:  # noqa: BLE001
        logger.warning("Seans belgisini cache'ga yozib bo'lmadi", exc_info=True)
    return revoked


def parse_device(user_agent: str, header_name: str = '') -> str:
    """Foydalanuvchiga ko'rsatiladigan qurilma nomi. Mobil ilova `X-Device-Name` yuborsa — o'sha."""
    header_name = (header_name or '').strip()
    if header_name:
        return header_name[:120]
    ua = user_agent or ''
    if not ua:
        return "Noma'lum qurilma"
    if re.match(r'^(okhttp|Dart|CFNetwork)', ua):
        return 'Mobil ilova'
    model = re.search(r'Android [\d.]+; ([^;)]+)', ua)
    if model:
        system = model.group(1).strip()
    elif 'iPhone' in ua:
        system = 'iPhone'
    elif 'iPad' in ua:
        system = 'iPad'
    elif 'Windows' in ua:
        system = 'Windows'
    elif 'Mac OS X' in ua or 'Macintosh' in ua:
        system = 'macOS'
    elif 'Android' in ua:
        system = 'Android'
    elif 'Linux' in ua:
        system = 'Linux'
    else:
        system = ''
    for needle, name in (('Edg/', 'Edge'), ('OPR/', 'Opera'), ('Firefox/', 'Firefox'), ('Chrome/', 'Chrome'), ('Safari/', 'Safari')):
        if needle in ua:
            browser = name
            break
    else:
        browser = ''
    return ' · '.join(part for part in (browser, system) if part)[:120] or ua[:60]


def parse_ua(user_agent: str) -> dict:
    """User-Agent -> `{browser, os, device_type}` (ota-ona kirishlar jadvali uchun). `device_type`: phone | tablet | computer."""
    ua = user_agent or ''
    if re.match(r'^(okhttp|Dart|CFNetwork)', ua):
        return {'browser': 'Mobil ilova', 'os': '', 'device_type': 'phone'}
    system, version = '', ''
    if m := re.search(r'Android ([\d.]+)', ua):
        system, version = 'Android', m.group(1)
    elif m := re.search(r'(?:iPhone|iPad|CPU) OS ([\d_]+)', ua):
        system, version = 'iOS', m.group(1).replace('_', '.')
    elif 'Windows' in ua:
        system = 'Windows'
    elif 'Mac OS X' in ua or 'Macintosh' in ua:
        system = 'macOS'
    elif 'Linux' in ua:
        system = 'Linux'
    browser = ''
    for needle, name in (('Edg/', 'Edge'), ('OPR/', 'Opera'), ('YaBrowser/', 'Yandex'), ('Firefox/', 'Firefox'), ('Chrome/', 'Chrome'), ('Safari/', 'Safari')):
        if needle in ua:
            browser = name
            pattern = r'Version/(\d+)' if name == 'Safari' else re.escape(needle) + r'(\d+)'  # Safari versiyasi `Version/17`, `Safari/604` emas
            if m := re.search(pattern, ua):
                browser = f'{name} {m.group(1)}'
            break
    if 'iPad' in ua or ('Android' in ua and 'Mobile' not in ua):
        device_type = 'tablet'
    elif 'Mobile' in ua or 'iPhone' in ua or 'Android' in ua:
        device_type = 'phone'
    else:
        device_type = 'computer'
    return {'browser': browser, 'os': f'{system} {version}'.strip(), 'device_type': device_type}


def client_ip(request):
    if request is None:
        return None
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    return (xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR')) or None


_geoip_reader = None
_geoip_failed = False


def city_for_ip(ip) -> str:
    """IP bo'yicha shahar nomi. `GEOIP_CITY_DB` (MaxMind GeoLite2-City `.mmdb` yo'li) sozlanmagan, kutubxona yoki fayl
    yo'q, yoki IP topilmasa — bo'sh qator (kirishni hech qachon to'xtatmaydi)."""
    global _geoip_reader, _geoip_failed
    path = getattr(settings, 'GEOIP_CITY_DB', '')
    if not ip or not path or _geoip_failed:
        return ''
    try:
        if _geoip_reader is None:
            import geoip2.database

            _geoip_reader = geoip2.database.Reader(path)
        record = _geoip_reader.city(str(ip))
        return (record.city.name or '')[:100]
    except Exception:  # noqa: BLE001 — AddressNotFound, fayl yo'q, kutubxona yo'q va h.k.
        if _geoip_reader is None:
            _geoip_failed = True  # fayl ochilmadi — har kirishda urinib o'tirmaymiz
        return ''


def country_for_ip(ip) -> str:
    """IP bo'yicha davlat nomi (GeoIP bazasi bo'lsagina; aks holda bo'sh)."""
    global _geoip_reader
    if not ip or not getattr(settings, 'GEOIP_CITY_DB', '') or _geoip_failed:
        return ''
    try:
        if _geoip_reader is None:
            import geoip2.database

            _geoip_reader = geoip2.database.Reader(settings.GEOIP_CITY_DB)
        return (_geoip_reader.city(str(ip)).country.name or '')[:100]
    except Exception:  # noqa: BLE001
        return ''


def _remember_language(user, request) -> None:
    """Kirishda ekranda tanlangan til (`Accept-Language`) saqlanadi: mijoz kirgach `preferred_language` ga o'tadi va u
    standart 'uz' bo'lib qolsa, boshqa tilda kirgan foydalanuvchi o'zbekchaga qaytib qolardi (2026-12-24)."""
    header = request.META.get('HTTP_ACCEPT_LANGUAGE', '') if request is not None else ''
    code = header.split(',')[0].split(';')[0].split('-')[0].strip().lower()
    if code in dict(settings.LANGUAGES) and code != user.preferred_language:
        user.preferred_language = code
        user.save(update_fields=['preferred_language'])


def start_session(user, request) -> UserSession:
    _remember_language(user, request)
    meta = request.META if request is not None else {}
    ip = client_ip(request)
    session = UserSession.objects.create(
        user=user, user_agent=(meta.get('HTTP_USER_AGENT') or '')[:300], ip=ip, city=city_for_ip(ip),
        device=parse_device(meta.get('HTTP_USER_AGENT', ''), meta.get('HTTP_X_DEVICE_NAME', '')),
    )
    extra = list(
        UserSession.objects.filter(user=user, revoked_at__isnull=True)
        .order_by('-last_active', '-created_at')[MAX_ACTIVE_SESSIONS:]
    )
    for old in extra:
        revoke(old)
    return session


def issue_refresh(user, request) -> RefreshToken:
    """Yangi kirish uchun refresh token (access shundan olinadi) — `sid` bilan."""
    refresh = RefreshToken.for_user(user)
    refresh['sid'] = str(start_session(user, request).id)
    return refresh


def ws_group_name(sid) -> str:
    """Shu seans (`sid`) tokeni bilan ochilgan barcha WebSocket ulanishlari (bildirishnoma, chat, doska)."""
    return f'ws_session_{sid}'


def _broadcast_revoked(session: UserSession) -> None:
    """Foydalanuvchining hamma qurilmalariga `session_revoked` (frontend o'z `sid` i bilan solishtiradi), so'ng shu seansning
    ochiq WS ulanishlarini 4401 bilan yopadi. Channel layer ishlamasa — faqat log (seans baribir bazada yopilgan)."""
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        from apps.notifications.realtime import group_name

        layer = get_channel_layer()
        if layer is None:
            return
        event = {'type': 'session_revoked', 'session_id': str(session.id)}
        async_to_sync(layer.group_send)(group_name(session.user_id), {'type': 'chat.signal', 'event': event})
        async_to_sync(layer.group_send)(ws_group_name(session.id), {'type': 'session.close', 'session_id': str(session.id)})
    except Exception:  # noqa: BLE001 — real-vaqt xabari seansni yopishni to'xtatmasin
        logger.warning('Seans %s yopildi, lekin WebSocket ulanishlariga xabar yetmadi', session.id, exc_info=True)


def revoke(session: UserSession) -> None:
    newly = session.revoked_at is None
    if newly:
        session.revoked_at = timezone.now()
        session.save(update_fields=['revoked_at', 'updated_at'])
        _forget_push_devices(session=session)
    _mark_revoked(session.id)
    if newly:
        _broadcast_revoked(session)


def revoke_by_token(refresh_token: str) -> None:
    """Chiqishda (logout): refresh tokendagi `sid` seansini yopadi. Yaroqsiz token e'tiborsiz qoladi."""
    try:
        sid = RefreshToken(refresh_token).get('sid')
    except Exception:  # noqa: BLE001
        return
    if sid:
        for session in UserSession.objects.filter(pk=sid, revoked_at__isnull=True):
            revoke(session)


def revoke_by_sid(user, sid) -> None:
    """Joriy so'rovning o'z seansini (faqat shu foydalanuvchiniki) yopadi."""
    for session in UserSession.objects.filter(pk=sid, user=user, revoked_at__isnull=True):
        revoke(session)


def revoke_all(user) -> None:
    for session in UserSession.objects.filter(user=user, revoked_at__isnull=True):
        revoke(session)
    _forget_push_devices(user=user)  # hamma seans yopildi — seanssiz (eski) qurilmalar va brauzer obunalari ham


def _forget_push_devices(*, session=None, user=None) -> None:
    """Yopilgan seansning mobil qurilmasiga bildirishnoma matni kelib turmasin (2026-12-06 audit). Ilova qayta kirganda o'zi qayta
    ro'yxatdan o'tadi."""
    from apps.notifications.models import PushDevice, PushSubscription

    if session is not None:
        PushDevice.objects.filter(session=session).delete()
    if user is not None:
        PushDevice.objects.filter(user=user).delete()
        PushSubscription.objects.filter(user=user).delete()


class SessionTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Login: odatiy token juftligi + yangi seans (`sid`)."""

    default_error_messages = {'no_active_account': _("Login yoki parol noto'g'ri.")}  # simplejwt'ning inglizcha matni o'rniga

    def validate(self, attrs):
        from . import services

        # `username` ga login yoki tasdiqlangan email yozish mumkin
        attrs = {**attrs, 'username': services.resolve_login(attrs.get('username'), attrs.get('password'))}
        data = super().validate(attrs)
        if self.user.two_factor_enabled:
            from . import services

            return services.two_factor_challenge(self.user)  # kod tasdiqlanmaguncha token berilmaydi
        refresh = RefreshToken(data['refresh'])
        refresh['sid'] = str(start_session(self.user, self.context.get('request')).id)
        data['refresh'] = str(refresh)
        data['access'] = str(refresh.access_token)
        data['must_change_password'] = self.user.must_change_password  # frontend birinchi kirishda parol almashtirish oynasini ochadi
        return data


class SessionTokenRefreshSerializer(TokenRefreshSerializer):
    """Token yangilash: bekor qilingan seans rad etiladi; `sid`siz eski token seansga ega bo'ladi."""

    def validate(self, attrs):
        token = RefreshToken(attrs['refresh'])  # yaroqsiz/blacklist bo'lsa shu yerda xato beradi
        sid = token.get('sid')
        now = timezone.now()
        if sid:
            session = UserSession.objects.filter(pk=sid, user_id=token.get('user_id')).first()
            if session is None or session.revoked_at is not None:
                raise InvalidToken('Seans yopilgan.')
            session.last_active = now
            session.save(update_fields=['last_active', 'updated_at'])
        else:
            from .models import User

            user = User.objects.filter(pk=token.get('user_id')).first()
            if user is not None:
                token['sid'] = str(start_session(user, self.context.get('request')).id)
                attrs = {**attrs, 'refresh': str(token)}
        return super().validate(attrs)
