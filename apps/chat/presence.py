"""Onlayn holati — WebSocket ulanishlarini cache'da sanaydi (har foydalanuvchi uchun ochiq ulanishlar soni).

Ulanish ochilganda +1, yopilganda -1. Server kutilmaganda o'chib qolsa hisoblagich eskirib qolishi mumkin —
shuning uchun kalit TTL bilan saqlanadi va har yangi ulanishda yangilanadi.
"""
import logging

from django.core.cache import cache
from django.utils import timezone

TTL = 6 * 60 * 60


def _key(user_id) -> str:
    return f'chat:online:{user_id}'


def mark_online(user_id) -> bool:
    """+1 ulanish. `True` — foydalanuvchi hozirgina onlayn bo'ldi (birinchi ochiq ulanish)."""
    key = _key(user_id)
    cache.add(key, 0, TTL)
    try:
        count = cache.incr(key)
    except ValueError:  # kalit shu orada o'chib ketgan
        cache.set(key, 1, TTL)
        count = 1
    cache.touch(key, TTL)
    return count == 1


def mark_offline(user_id) -> bool:
    """-1 ulanish. `True` — oxirgi ulanish yopildi (foydalanuvchi oflayn bo'ldi)."""
    key = _key(user_id)
    try:
        left = cache.decr(key)
    except ValueError:
        return False
    if left <= 0:
        cache.delete(key)
        return True
    return False


def direct_partner_ids(user_id) -> list:
    """Shu foydalanuvchi bilan ochiq yoki kutilayotgan 1:1 suhbati bor odamlar (bloklangan/spam emas)."""
    from django.db.models import Q

    from .models import ChatRoom

    rows = ChatRoom.objects.filter(
        Q(teacher_id=user_id) | Q(student_id=user_id), kind=ChatRoom.Kind.DIRECT,
        direct_status__in=[ChatRoom.DirectStatus.ACTIVE, ChatRoom.DirectStatus.PENDING],
    ).values_list('teacher_id', 'student_id')
    return list({str(other) for pair in rows for other in pair if other and str(other) != str(user_id)})


def broadcast_presence(user_id, online: bool, last_seen_at=None) -> None:
    """1:1 suhbatdoshlarga `{"type": "presence", ...}` (bildirishnoma WS orqali) — sarlavhadagi "oxirgi faollik" darhol yangilanadi."""
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer
        from rest_framework.fields import DateTimeField

        from apps.notifications.realtime import group_name

        layer = get_channel_layer()
        partners = direct_partner_ids(user_id) if layer is not None else []
        if not partners:
            return
        event = {
            'type': 'presence', 'user_id': str(user_id), 'is_online': online,
            'last_seen_at': DateTimeField().to_representation(last_seen_at) if last_seen_at else None,
        }
        for partner in partners:
            async_to_sync(layer.group_send)(group_name(partner), {'type': 'chat.signal', 'event': event})
    except Exception:  # noqa: BLE001 — onlayn belgisi ulanishni buzmasin
        logging.getLogger('apps').warning('presence xabari yuborilmadi (user %s)', user_id, exc_info=True)


def online_ids(user_ids) -> set:
    ids = [str(i) for i in user_ids]
    found = cache.get_many([_key(i) for i in ids])
    return {i for i in ids if (found.get(_key(i)) or 0) > 0}


SEEN_THROTTLE = 120  # soniya: oxirgi faollik bazaga ko'pi bilan 2 daqiqada bir yoziladi


def touch_last_seen(user_id, force: bool = False) -> None:
    """`User.last_seen_at` ni yangilaydi (har so'rovda emas — cache bilan cheklangan). `force` — chat ulanishi yopilganda."""
    from apps.accounts.models import User

    try:
        fresh = cache.add(f'chat:seen:{user_id}', 1, SEEN_THROTTLE)
    except Exception:  # noqa: BLE001 — cache ishlamasa so'rov to'xtamasin
        return
    if fresh or force:
        User.objects.filter(pk=user_id).update(last_seen_at=timezone.now())


PRESENCE_STATES = ('active', 'away')


class PresenceMixin:
    """WebSocket ulanishining onlayn hisobi (2026-12-05). Ochiq ulanish "faol" sanaladi; mijoz
    `{"type": "presence", "state": "away"}` yuborsa (web: tab yashirildi, mobil: ilova fonga o'tdi) shu ulanish
    hisobdan chiqadi, `"active"` — qaytadi. Foydalanuvchining oxirgi faol ulanishi chiqsa — oflayn, `last_seen_at` = hozir,
    1:1 suhbatdoshlarga `presence` hodisasi. Boshqa tab yoki qurilma faol bo'lsa onlayn qoladi."""

    presence_active = False

    async def presence_enter(self):
        await self._presence_switch(True)

    async def presence_leave(self):
        await self._presence_switch(False)

    async def presence_receive(self, content) -> bool:
        """`presence` xabari bo'lsa qayta ishlaydi va `True` qaytaradi."""
        if content.get('type') != 'presence':
            return False
        state = content.get('state')
        if state in PRESENCE_STATES:
            await self._presence_switch(state == 'active')
        return True

    async def _presence_switch(self, active: bool):
        from channels.db import database_sync_to_async

        if active == self.presence_active:
            return
        self.presence_active = active
        await database_sync_to_async(_apply_presence)(self.scope['user'].id, active)


def _apply_presence(user_id, active: bool) -> None:
    from apps.accounts.models import User

    if active:
        if mark_online(user_id):
            seen = User.objects.filter(pk=user_id).values_list('last_seen_at', flat=True).first()
            broadcast_presence(user_id, True, seen)
        return
    went_offline = mark_offline(user_id)
    touch_last_seen(user_id, force=True)
    if went_offline:
        broadcast_presence(user_id, False, timezone.now())
