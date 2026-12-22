"""WebSocket uchun JWT autentifikatsiya.

Brauzer WebSocket'da Authorization header yubora olmaydi — shuning uchun
access token query-string orqali keladi:

    wss://<domain>/ws/chat/<room_id>/?token=<access>

Token SimpleJWT bilan tekshiriladi; yaroqsiz/yo'q bo'lsa scope['user']
AnonymousUser bo'ladi va consumer ulanishni 4401 bilan yopadi.
"""
import logging
from urllib.parse import parse_qs

from channels.db import database_sync_to_async

from apps.core.text import drop_half_emoji, map_text


@database_sync_to_async
def _user_from_token(raw_token: str):
    from django.contrib.auth.models import AnonymousUser
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import AccessToken

    from apps.accounts.models import User

    try:
        from apps.accounts import sessions

        token = AccessToken(raw_token)
        if token.get('sid') and sessions.is_revoked(token['sid']):
            return AnonymousUser()  # chiqarib yuborilgan seans
        return User.objects.get(pk=token['user_id'], is_active=True)  # bloklangan akkaunt ulanolmasin (HTTP bilan bir xil)
    except (TokenError, User.DoesNotExist):  # yaroqsiz token / user yo'q — odatiy holat
        return AnonymousUser()
    except Exception:  # noqa: BLE001 — baza/cache nosozligi ham 4401 bo'lib ko'rinadi: sababi log'da qolsin
        logging.getLogger('apps').exception('websocket auth failed')
        return AnonymousUser()


def _sid_from_token(raw_token: str) -> str:
    """Tokendagi seans (`sid`) — yaroqsiz yoki eski (sid'siz) tokenda bo'sh."""
    from rest_framework_simplejwt.tokens import AccessToken

    try:
        return str(AccessToken(raw_token).get('sid') or '')
    except Exception:  # noqa: BLE001
        return ''


class JWTAuthMiddleware:
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        from django.contrib.auth.models import AnonymousUser

        params = parse_qs(scope.get('query_string', b'').decode())
        raw = (params.get('token') or [''])[0]
        scope['user'] = await _user_from_token(raw) if raw else AnonymousUser()
        scope['session_id'] = _sid_from_token(raw) if raw and scope['user'].is_authenticated else ''
        if scope.get('type') != 'websocket':
            return await self.inner(scope, receive, send)
        return await _logged(self.inner, scope, receive, send)


async def _logged(inner, scope, receive, send):
    """WS ulanishi uchun access log (logs/access.log): ulanish tugaganda bitta qator — yo'l, foydalanuvchi, qabul
    qilindimi, yopilish kodi va davomiyligi. Token yozilmaydi."""
    import logging
    import time

    state = {'accepted': False, 'code': None}
    started = time.monotonic()

    async def watching_send(message):
        kind = message.get('type')
        if kind == 'websocket.accept':
            state['accepted'] = True
        elif kind == 'websocket.close':
            state['code'] = message.get('code', 1000)
        await send(message)

    try:
        return await inner(scope, receive, watching_send)
    finally:
        user = scope.get('user')
        logging.getLogger('apps.access').info(
            'WS %s %s %ds user=%s close=%s',
            scope.get('path', ''), 'accepted' if state['accepted'] else 'rejected', time.monotonic() - started,
            user.pk if user is not None and user.is_authenticated else '-', state['code'] or '-',
        )


class ResilientJsonMixin:
    """Barcha WS consumer'lar uchun (2026-12-06): ulanish bitta noto'g'ri xabardan yiqilmasin va mijoz uning tirikligini
    tekshira olsin.

    - Heartbeat: `{"type": "ping"}` (yoki oddiy `ping` matni) -> `{"type": "pong", "ts": <yuborilgan ts>}`. Mijoz har ~25
      soniyada yuboradi; javob ~10 soniyada kelmasa ulanish o'lik (tarmoq almashgan, uyqu rejimi) — qayta ulanadi.
    - JSON bo'lmagan matn, obyekt bo'lmagan JSON va binar xabar e'tiborsiz qoldiriladi (ilgari consumer xato bilan
      yiqilib, ulanish 1011 bilan uzilardi).
    - Bitta xabarni qayta ishlashdagi kutilmagan xato log'ga yoziladi, ulanish ochiq qoladi.
    """

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        if text_data is None:
            return
        raw = text_data.strip()
        if raw.lower() in ('ping', '"ping"'):
            await self.send_json({'type': 'pong'})
            return
        try:
            content = await self.decode_json(raw)
        except ValueError:
            return
        if not isinstance(content, dict):
            return
        content = map_text(content, lambda text: drop_half_emoji(text).replace('\x00', ''))  # REST'dagi kabi
        if content.get('type') == 'ping':
            await self.send_json({'type': 'pong', 'ts': content.get('ts')})
            return
        try:
            await self.receive_json(content, **kwargs)
        except Exception as exc:  # noqa: BLE001
            from channels.exceptions import StopConsumer

            if isinstance(exc, StopConsumer):
                raise
            logging.getLogger('apps').exception('websocket xabari qayta ishlanmadi: %s', self.scope.get('path', ''))


class SessionBoundMixin:
    """WS consumer'lar uchun: ulanish o'z seansi guruhiga qo'shiladi va seans yopilganda (`sessions.revoke`) server uni
    4401 kodi bilan yopadi — chiqarilgan qurilma keyingi API so'rovini kutmasdan darhol chiqadi."""

    async def join_session_group(self):
        sid = self.scope.get('session_id')
        if sid:
            from apps.accounts.sessions import ws_group_name

            self._session_group = ws_group_name(sid)
            await self.channel_layer.group_add(self._session_group, self.channel_name)

    async def leave_session_group(self):
        group = getattr(self, '_session_group', None)
        if group:
            await self.channel_layer.group_discard(group, self.channel_name)

    async def session_close(self, event):
        await self.close(code=4401)
