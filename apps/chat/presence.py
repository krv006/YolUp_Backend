"""Onlayn holati (2026-12-05 qayta yozildi): har bir FAOL WebSocket ulanishi o'z "ijarasi" (lease) bilan saqlanadi.

Foydalanuvchi bo'yicha `{ulanish_id: muddati}` (Redis'da hash, boshqa cache'da lug'at). Faol ulanish ijarasini
`HEARTBEAT` soniyada bir uzaytiradi; `away` yoki yopilganda o'chiradi. Onlayn = muddati o'tmagan kamida bitta ijara.

Avval oddiy hisoblagich (+1 / -1) edi: ulanish yopilish xabarisiz o'lsa (deploy'da server qayta ishga tushdi, tarmoq
uzildi) hisob kamaymay qolib, foydalanuvchi 6 soatgacha "Hozir onlayn" ko'rinardi. Endi o'lik ulanish ko'pi bilan
`LEASE` soniyada o'z-o'zidan yo'qoladi va eskirgan hisob degan narsa yo'q: qolgan ulanishlar yopilganda foydalanuvchi
darhol oflayn bo'ladi va suhbatdoshlarga `presence` hodisasi boradi.
"""
import logging
import time
import uuid

from django.core.cache import cache, caches
from django.utils import timezone

LEASE = 75  # soniya: shu vaqt ichida uzaytirilmagan ijara — ulanish o'lgan
HEARTBEAT = 25  # soniya: faol ulanish ijarani shuncha vaqtda bir uzaytiradi
KEY_TTL = LEASE * 2


def _key(user_id) -> str:
    return f'chat:conns:{user_id}'


def _redis():
    """Redis cache bo'lsa (production) — xom klient (atomar hash amallari uchun), aks holda `None`."""
    from django.core.cache.backends.redis import RedisCache

    backend = caches['default']
    if isinstance(backend, RedisCache):
        return backend, backend._cache.get_client(write=True)
    return None, None


def _read(user_id) -> dict:
    backend, client = _redis()
    if client is not None:
        raw = client.hgetall(backend.make_and_validate_key(_key(user_id)))
        return {k.decode() if isinstance(k, bytes) else k: float(v) for k, v in raw.items()}
    return dict(cache.get(_key(user_id)) or {})


def _put(user_id, conn: str, until: float) -> None:
    backend, client = _redis()
    if client is not None:
        key = backend.make_and_validate_key(_key(user_id))
        client.hset(key, conn, until)
        client.expire(key, KEY_TTL)
        return
    data = _read(user_id)
    data[conn] = until
    cache.set(_key(user_id), data, KEY_TTL)


def _drop(user_id, conns) -> None:
    conns = list(conns)
    if not conns:
        return
    backend, client = _redis()
    if client is not None:
        client.hdel(backend.make_and_validate_key(_key(user_id)), *conns)
        return
    data = _read(user_id)
    for conn in conns:
        data.pop(conn, None)
    if data:
        cache.set(_key(user_id), data, KEY_TTL)
    else:
        cache.delete(_key(user_id))


def _live(user_id, now=None) -> dict:
    """Muddati o'tmagan ijaralar; o'tganlari shu yerda tozalanadi."""
    now = now or time.time()
    data = _read(user_id)
    dead = [conn for conn, until in data.items() if until <= now]
    _drop(user_id, dead)
    return {conn: until for conn, until in data.items() if until > now}


def mark_online(user_id, conn: str | None = None) -> bool:
    """Ulanish faol (ochildi, `active` yoki ijara uzaytirildi). `True` — foydalanuvchi shu bilan onlayn bo'ldi
    (boshqa tirik ulanishi yo'q edi). `conn` berilmasa — yangi alohida ulanish sifatida yoziladi."""
    conn = conn or uuid.uuid4().hex
    was_online = bool(_live(user_id))
    _put(user_id, conn, time.time() + LEASE)
    return not was_online


def heartbeat(user_id, conn: str) -> bool:
    """Faol ulanish tirik: ijara uzayadi, `last_seen_at` (cheklangan) yangilanadi. `True` — ulanishning ijarasi
    allaqachon o'chib ketgan va foydalanuvchi shu bilan qayta onlayn bo'ldi."""
    revived = not _live(user_id)
    _put(user_id, conn, time.time() + LEASE)
    touch_last_seen(user_id)
    return revived


def mark_offline(user_id, conn: str | None = None) -> bool:
    """Ulanish faol emas (yopildi yoki `away`). `True` — boshqa tirik ulanish qolmadi (foydalanuvchi oflayn bo'ldi).
    `conn` berilmasa — istalgan bitta ulanish olib tashlanadi."""
    live = _live(user_id)
    if conn is None:
        if not live:
            return False
        conn = next(iter(live))
    elif conn not in live:
        return False
    _drop(user_id, [conn])
    return not (set(live) - {conn})


def _direct_rooms(user_id) -> list:
    """[(xona_id, teacher_id, student_id)] — ochiq yoki kutilayotgan 1:1 suhbatlar (bloklangan/spam emas)."""
    from django.db.models import Q

    from .models import ChatRoom

    return list(ChatRoom.objects.filter(
        Q(teacher_id=user_id) | Q(student_id=user_id), kind=ChatRoom.Kind.DIRECT,
        direct_status__in=[ChatRoom.DirectStatus.ACTIVE, ChatRoom.DirectStatus.PENDING],
    ).values_list('id', 'teacher_id', 'student_id'))


def direct_partner_ids(user_id) -> list:
    """Shu foydalanuvchi bilan ochiq yoki kutilayotgan 1:1 suhbati bor odamlar (bloklangan/spam emas)."""
    rows = _direct_rooms(user_id)
    return list({str(other) for _room, *pair in rows for other in pair if other and str(other) != str(user_id)})


def _observer_ids(user_id) -> set:
    """Shu o'quvchini kuzatayotgan (tasdiqlangan) kuzatuvchilar."""
    from apps.accounts.models import ParentChildLink

    return {str(i) for i in ParentChildLink.objects.filter(
        student_id=user_id, status=ParentChildLink.Status.APPROVED,
    ).values_list('parent_id', flat=True)}


def broadcast_presence(user_id, online: bool, last_seen_at=None) -> None:
    """1:1 suhbatdoshlarga `{"type": "presence", ...}` — sarlavhadagi "onlayn" / "oxirgi faollik" darhol yangilanadi.
    Ikki yo'l bilan: suhbatdoshning `ws/notifications/` ulanishiga va o'sha 1:1 xonaning `ws/chat/<room_id>/` ulanishiga
    (2026-12-05: chat sahifasi faqat xona ulanishini tinglasa ham sarlavha yangilansin)."""
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer
        from rest_framework.fields import DateTimeField

        from apps.notifications.realtime import group_name

        from .consumers import group_name as room_group_name

        layer = get_channel_layer()
        if layer is None:
            return
        rooms = _direct_rooms(user_id)
        partners = {str(other) for _room, *pair in rooms for other in pair if other and str(other) != str(user_id)}
        partners |= _observer_ids(user_id)  # kuzatuvchi farzandi bilan chati bo'lmasa ham uning holatini ko'rib turadi
        event = {
            'type': 'presence', 'user_id': str(user_id), 'is_online': online,
            'last_seen_at': DateTimeField().to_representation(last_seen_at) if last_seen_at else None,
        }
        for partner in partners:
            async_to_sync(layer.group_send)(group_name(partner), {'type': 'chat.signal', 'event': event})
        for room_id, *_pair in rooms:
            async_to_sync(layer.group_send)(room_group_name(room_id), {'type': 'chat.event', 'event': event})
    except Exception:  # noqa: BLE001 — onlayn belgisi ulanishni buzmasin
        logging.getLogger('apps').warning('presence xabari yuborilmadi (user %s)', user_id, exc_info=True)


def room_connection(room_id, conn: str) -> str:
    """Chat ulanishining nomi: qaysi xonaga ochilgani ijaraning o'zida saqlanadi."""
    return f'{room_id}|{conn}'


def viewing_ids(user_ids, room_id) -> set:
    """Shu chatni HOZIR ochib turganlar (faol, muddati o'tmagan chat ulanishi bor). `online_ids` kabi bitta paketda o'qiydi."""
    ids = [str(i) for i in user_ids]
    now, prefix = time.time(), room_connection(room_id, '')
    backend, client = _redis()
    if client is not None:
        pipe = client.pipeline()
        for i in ids:
            pipe.hgetall(backend.make_and_validate_key(_key(i)))
        rows = [{k.decode() if isinstance(k, bytes) else k: v for k, v in raw.items()} for raw in pipe.execute()]
    else:
        found = cache.get_many([_key(i) for i in ids])
        rows = [found.get(_key(i)) or {} for i in ids]
    return {
        i for i, row in zip(ids, rows)
        if any(conn.startswith(prefix) and float(until) > now for conn, until in row.items())
    }


def online_ids(user_ids) -> set:
    """Kamida bitta muddati o'tmagan ijarasi bor foydalanuvchilar."""
    ids = [str(i) for i in user_ids]
    now = time.time()
    backend, client = _redis()
    if client is not None:
        pipe = client.pipeline()
        for i in ids:
            pipe.hvals(backend.make_and_validate_key(_key(i)))
        rows = pipe.execute()
        return {i for i, values in zip(ids, rows) if any(float(v) > now for v in values)}
    found = cache.get_many([_key(i) for i in ids])
    return {i for i in ids if any(until > now for until in (found.get(_key(i)) or {}).values())}


SEEN_THROTTLE = 120  # soniya: oxirgi faollik bazaga ko'pi bilan 2 daqiqada bir yoziladi


def touch_last_seen(user_id, force: bool = False) -> bool:
    """`User.last_seen_at` ni yangilaydi (har so'rovda emas — cache bilan cheklangan). `force` — chat ulanishi yopilganda.
    Qaytaradi: bazaga yozildimi."""
    from apps.accounts.models import User

    try:
        fresh = cache.add(f'chat:seen:{user_id}', 1, SEEN_THROTTLE)
    except Exception:  # noqa: BLE001 — cache ishlamasa so'rov to'xtamasin
        return False
    if not (fresh or force):
        return False
    User.objects.filter(pk=user_id).update(last_seen_at=timezone.now())
    return True


def touch_from_request(user_id) -> None:
    """HTTP so'rovdagi faollik (2026-12-20). WebSocket'i ochiq bo'lmagan foydalanuvchining (masalan kuzatuvchi ilovasi) vaqti bazada
    yangilanar, lekin suhbatdoshining ochiq sarlavhasida eski vaqt qolardi. Endi yangi vaqt unga ham yuboriladi. Ulanishi ochiq
    bo'lsa shart emas: u baribir onlayn ko'rinadi."""
    if not touch_last_seen(user_id):
        return
    from apps.core import background

    try:
        if not online_ids([user_id]):
            background.run(broadcast_presence, user_id, False, timezone.now())
    except Exception:  # noqa: BLE001 — onlayn belgisi so'rovni buzmasin
        logging.getLogger('apps').warning('presence xabari yuborilmadi (user %s)', user_id, exc_info=True)


PRESENCE_STATES = ('active', 'away')


class PresenceMixin:
    """WebSocket ulanishining onlayn hisobi (2026-12-05). Ochiq ulanish "faol" sanaladi; mijoz
    `{"type": "presence", "state": "away"}` yuborsa (web: tab yashirildi, mobil: ilova fonga o'tdi) shu ulanish
    hisobdan chiqadi, `"active"` — qaytadi. Foydalanuvchining oxirgi faol ulanishi chiqsa — oflayn, `last_seen_at` = hozir,
    1:1 suhbatdoshlarga `presence` hodisasi. Boshqa tab yoki qurilma faol bo'lsa onlayn qoladi."""

    presence_active = False
    _presence_task = None

    def presence_conn(self) -> str:
        return self.channel_name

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
        self._presence_beat(active)
        await database_sync_to_async(_apply_presence)(self.scope['user'].id, active, self.presence_conn())

    def _presence_beat(self, active: bool):
        """Faol ulanish ijarasini davriy uzaytiradi; `away` yoki yopilishda to'xtaydi."""
        import asyncio

        if self._presence_task is not None:
            self._presence_task.cancel()
            self._presence_task = None
        if active:
            self._presence_task = asyncio.ensure_future(self._presence_loop())

    async def _presence_loop(self):
        import asyncio

        from channels.db import database_sync_to_async

        user_id = self.scope['user'].id
        while True:
            await asyncio.sleep(HEARTBEAT)
            try:
                if await database_sync_to_async(heartbeat)(user_id, self.presence_conn()):
                    await database_sync_to_async(_announce_online)(user_id)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 — ijara xatosi ulanishni buzmasin
                logging.getLogger('apps').warning('presence heartbeat xatosi (user %s)', user_id, exc_info=True)


def _announce_online(user_id) -> None:
    from apps.accounts.models import User

    seen = User.objects.filter(pk=user_id).values_list('last_seen_at', flat=True).first()
    broadcast_presence(user_id, True, seen)


def _apply_presence(user_id, active: bool, conn: str | None = None) -> None:
    if active:
        if mark_online(user_id, conn):
            _announce_online(user_id)
        touch_last_seen(user_id)
        return
    went_offline = mark_offline(user_id, conn)
    touch_last_seen(user_id, force=True)
    if went_offline:
        broadcast_presence(user_id, False, timezone.now())
