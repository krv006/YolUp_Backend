"""Onlayn holat ijarasi (2026-12-05): o'lik ulanish (server qayta ishga tushdi, tarmoq uzildi) foydalanuvchini
soatlab "onlayn" qoldirmaydi; qolgan ulanishlar yopilganda darhol oflayn bo'ladi."""
import uuid
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.chat import presence


class PresenceLeaseTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create(username=f'pl_{uuid.uuid4().hex[:6]}', role=User.Role.STUDENT)
        self.uid = str(self.user.id)

    def later(self, seconds):
        real = presence.time.time
        return mock.patch.object(presence.time, 'time', lambda: real() + seconds)

    def test_dead_connection_expires_by_itself(self):
        self.assertTrue(presence.mark_online(self.uid, 'a'))
        self.assertFalse(presence.mark_online(self.uid, 'b'))
        self.assertEqual(presence.online_ids([self.uid]), {self.uid})
        with self.later(presence.LEASE + 1):  # ikkalasi ham yopilish xabarisiz o'ldi
            self.assertEqual(presence.online_ids([self.uid]), set())

    def test_after_a_dead_connection_the_live_one_decides(self):
        """Deploy: eski ulanish o'ldi, mijoz qayta ulandi. Qayta ulangan ulanish yopilsa — darhol oflayn (eskirgan hisob yo'q)."""
        presence.mark_online(self.uid, 'old')
        with self.later(presence.LEASE + 1):
            self.assertTrue(presence.mark_online(self.uid, 'new'))
            self.assertTrue(presence.mark_offline(self.uid, 'new'))
            self.assertEqual(presence.online_ids([self.uid]), set())

    def test_other_tab_keeps_the_user_online(self):
        presence.mark_online(self.uid, 'a')
        presence.mark_online(self.uid, 'b')
        self.assertFalse(presence.mark_offline(self.uid, 'a'))
        self.assertEqual(presence.online_ids([self.uid]), {self.uid})
        self.assertTrue(presence.mark_offline(self.uid, 'b'))
        self.assertFalse(presence.mark_offline(self.uid, 'b'))  # ortiqcha yopilish

    def test_heartbeat_extends_the_lease_and_last_seen(self):
        presence.mark_online(self.uid, 'a')
        User.objects.filter(pk=self.uid).update(last_seen_at=timezone.now() - timedelta(hours=1))
        cache.delete(f'chat:seen:{self.uid}')
        with self.later(presence.LEASE - 5):
            self.assertFalse(presence.heartbeat(self.uid, 'a'))
        with self.later(presence.LEASE + 30):  # birinchi muddatdan keyin ham tirik — uzaytirilgan
            self.assertEqual(presence.online_ids([self.uid]), {self.uid})
        self.user.refresh_from_db()
        self.assertGreater(self.user.last_seen_at, timezone.now() - timedelta(minutes=1))

    def test_viewers_of_a_chat_are_told_apart_from_the_merely_online(self):
        presence.mark_online(self.uid, 'notif-socket')
        self.assertEqual(presence.viewing_ids([self.uid], 'r1'), set())
        presence.mark_online(self.uid, presence.room_connection('r1', 'ws'))
        self.assertEqual(presence.viewing_ids([self.uid], 'r1'), {self.uid})
        self.assertEqual(presence.viewing_ids([self.uid], 'r2'), set())
        with self.later(presence.LEASE + 1):
            self.assertEqual(presence.viewing_ids([self.uid], 'r1'), set())

    def test_heartbeat_after_expiry_revives(self):
        presence.mark_online(self.uid, 'a')
        with self.later(presence.LEASE + 1):
            self.assertTrue(presence.heartbeat(self.uid, 'a'))
            self.assertEqual(presence.online_ids([self.uid]), {self.uid})


class _FakeRedis:
    """redis-py ga o'xshash minimal klient: bytes qaytaradi (production'dagi Redis yo'li uchun)."""

    def __init__(self):
        self.data = {}

    def hset(self, key, field, value):
        self.data.setdefault(key, {})[field.encode()] = str(value).encode()

    def hdel(self, key, *fields):
        for field in fields:
            self.data.get(key, {}).pop(field.encode(), None)

    def hgetall(self, key):
        return dict(self.data.get(key, {}))

    def hvals(self, key):
        return list(self.data.get(key, {}).values())

    def expire(self, key, seconds):
        return True

    def pipeline(self):
        client, calls = self, []

        class Pipe:
            def hvals(self, key):
                calls.append((client.hvals, key))

            def hgetall(self, key):
                calls.append((client.hgetall, key))

            def execute(self):
                return [read(key) for read, key in calls]

        return Pipe()


class _FakeBackend:
    def make_and_validate_key(self, key):
        return f':1:{key}'


class PresenceRedisPathTests(PresenceLeaseTests):
    """Xuddi shu qoidalar Redis hash yo'lida (bytes kalit/qiymatlar bilan)."""

    def setUp(self):
        super().setUp()
        fake = _FakeRedis()
        patcher = mock.patch.object(presence, '_redis', lambda: (_FakeBackend(), fake))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fake = fake

    def test_uses_the_redis_hash(self):
        presence.mark_online(self.uid, 'chan.1')
        self.assertEqual(list(self.fake.data[f':1:chat:conns:{self.uid}']), [b'chan.1'])


class PresenceHeartbeatOverWebSocketTests(TransactionTestCase):
    async def test_active_socket_renews_and_away_stops(self):
        import asyncio

        from channels.db import database_sync_to_async
        from channels.testing import WebsocketCommunicator
        from rest_framework_simplejwt.tokens import AccessToken

        from root.asgi import application

        user = await database_sync_to_async(User.objects.create)(username='hb_s', role=User.Role.STUDENT)
        beats = []
        real = presence.heartbeat

        def counting(user_id, conn):
            beats.append(conn)
            return real(user_id, conn)

        with mock.patch.object(presence, 'HEARTBEAT', 0.05), mock.patch.object(presence, 'heartbeat', counting):
            ws = WebsocketCommunicator(application, f'/ws/notifications/?token={AccessToken.for_user(user)}')
            self.assertTrue((await ws.connect())[0])
            await asyncio.sleep(0.3)
            self.assertGreaterEqual(len(beats), 2)
            online = await database_sync_to_async(presence.online_ids)([user.id])
            self.assertEqual(online, {str(user.id)})

            await ws.send_json_to({'type': 'presence', 'state': 'away'})
            await asyncio.sleep(0.15)
            count = len(beats)
            await asyncio.sleep(0.2)
            self.assertEqual(len(beats), count)  # `away` dan keyin yangilanmaydi
            self.assertEqual(await database_sync_to_async(presence.online_ids)([user.id]), set())
            await ws.disconnect()


class PresenceInRoomSocketTests(TransactionTestCase):
    async def test_open_chat_page_gets_presence_on_the_room_socket(self):
        """Chat sahifasi faqat `ws/chat/<room_id>/` ni tinglasa ham sarlavha yangilanadi (2026-12-05)."""
        from channels.db import database_sync_to_async
        from channels.testing import WebsocketCommunicator
        from rest_framework_simplejwt.tokens import AccessToken

        from apps.chat.models import ChatRoom
        from root.asgi import application

        cache.clear()
        teacher = await database_sync_to_async(User.objects.create)(username='pr_t', role=User.Role.TEACHER, is_approved=True)
        student = await database_sync_to_async(User.objects.create)(username='pr_s', role=User.Role.STUDENT)
        room = await database_sync_to_async(ChatRoom.objects.create)(
            kind=ChatRoom.Kind.DIRECT, teacher=teacher, student=student, direct_status=ChatRoom.DirectStatus.ACTIVE,
        )

        async def until_presence(ws, online):
            for _ in range(10):
                event = await ws.receive_json_from(timeout=3)
                if event.get('type') == 'presence' and event.get('user_id') == str(student.id):
                    if event['is_online'] == online:
                        return event
            self.fail('presence hodisasi kelmadi')

        page = WebsocketCommunicator(application, f'/ws/chat/{room.id}/?token={AccessToken.for_user(teacher)}')
        self.assertTrue((await page.connect())[0])
        app = WebsocketCommunicator(application, f'/ws/notifications/?token={AccessToken.for_user(student)}')
        self.assertTrue((await app.connect())[0])
        await until_presence(page, True)  # o'quvchi ilovani ochdi — "onlayn"

        await app.send_json_to({'type': 'presence', 'state': 'away'})
        event = await until_presence(page, False)  # fonga o'tdi — "oxirgi faollik"
        self.assertIsNotNone(event['last_seen_at'])
        await app.disconnect()
        await page.disconnect()
