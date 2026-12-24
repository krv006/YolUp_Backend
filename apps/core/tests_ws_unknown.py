"""Noma'lum WebSocket manzili toza rad etiladi: istisno ham, 500 ham emas."""
from channels.testing import WebsocketCommunicator
from django.test import SimpleTestCase

from root.asgi import application


class UnknownWebSocketPathTests(SimpleTestCase):
    async def test_an_unknown_path_is_rejected_without_an_exception(self):
        """2026-12-24: `ws/chat/qa-r3/` kabi manzil `ValueError: No route found` berib, har urinishda traceback yozardi."""
        for path in ('/ws/chat/qa-r3/', '/ws/chat/undefined/', '/ws/board/1/', '/ws/nomalum/', '/'):
            communicator = WebsocketCommunicator(application, path)
            connected, code = await communicator.connect(timeout=3)
            self.assertFalse(connected, path)
            self.assertEqual(code, 4404, path)
            await communicator.disconnect()
