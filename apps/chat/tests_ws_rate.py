"""WebSocket orqali xabar yuborish ham REST kabi chegaralanadi: aks holda bitta ulanish guruhni xabarga ko'mib tashlaydi."""
from channels.db import database_sync_to_async
from django.test import TransactionTestCase, override_settings

from . import tests_ws_access
from .models import Message


@override_settings(CHAT_WS_MESSAGES_PER_MINUTE=3)
class SocketMessageRateTests(TransactionTestCase):
    # sinf emas, modul import qilinadi: aks holda uning testlari bu yerda qayta yuradi
    setUp, open = tests_ws_access.SocketAccessTests.setUp, tests_ws_access.SocketAccessTests.open

    async def reply(self, comm, kind):
        while True:
            event = await comm.receive_json_from(timeout=3)
            if event['type'] == kind:
                return event

    async def test_messages_over_the_limit_are_refused_without_closing_the_socket(self):
        comm = await self.open(self.student, f'chat/{self.room.id}')
        for number in range(3):
            await comm.send_json_to({'type': 'message', 'text': f'salom {number}'})
            await self.reply(comm, 'message')
        await comm.send_json_to({'type': 'message', 'text': 'ortiqcha'})
        self.assertTrue((await self.reply(comm, 'error'))['detail'])
        count = database_sync_to_async(Message.objects.filter(room=self.room, sender=self.student).count)
        self.assertEqual(await count(), 3)
        await comm.send_json_to({'type': 'ping'})  # ulanish ochiq qoladi
        await self.reply(comm, 'pong')
        await comm.disconnect()
