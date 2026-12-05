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
