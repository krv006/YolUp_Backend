"""WS heartbeat va bardoshlilik (2026-12-06): `ping` -> `pong`; noto'g'ri xabar ulanishni uzmaydi."""
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from rest_framework.test import APITransactionTestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from root.asgi import application


class WebsocketHeartbeatTests(APITransactionTestCase):
    # TransactionTestCase: `database_sync_to_async` har chaqiruvda `close_old_connections()` qiladi; `TestCase` tranzaksiyasi
    # ichida (autocommit o'chiq) Django ulanishni yopib yuboradi va Postgres'da test yiqiladi (sqlite'da ko'rinmaydi)
    async def connect(self):
        user = await database_sync_to_async(User.objects.create_user)(username='ws_hb', password='x', role=User.Role.STUDENT)
        comm = WebsocketCommunicator(application, f'/ws/notifications/?token={AccessToken.for_user(user)}')
        connected, _ = await comm.connect()
        self.assertTrue(connected)
        return comm

    async def test_ping_gets_pong(self):
        comm = await self.connect()
        await comm.send_json_to({'type': 'ping', 'ts': 123})
        self.assertEqual(await comm.receive_json_from(timeout=3), {'type': 'pong', 'ts': 123})
        await comm.send_to(text_data='ping')
        self.assertEqual(await comm.receive_json_from(timeout=3), {'type': 'pong'})
        await comm.disconnect()

    async def test_garbage_does_not_close_the_connection(self):
        comm = await self.connect()
        for junk in ('not json', '[1, 2]', '"text"', '{"type": "presence", "state": 5}', '{}'):
            await comm.send_to(text_data=junk)
        await comm.send_to(bytes_data=b'\x00\x01')
        await comm.send_json_to({'type': 'ping'})
        self.assertEqual(await comm.receive_json_from(timeout=3), {'type': 'pong', 'ts': None})  # ulanish hali ochiq
        await comm.disconnect()
