"""Umumiy WebSocket yordamchilari."""
from channels.generic.websocket import AsyncWebsocketConsumer


class UnknownPathConsumer(AsyncWebsocketConsumer):
    """Noma'lum manzilga ulanishni `4404` bilan rad etadi. Busiz `URLRouter` `ValueError` ko'tarib, har urinishda
    traceback va `500` yozardi (2026-12-24). Marshrutlar ro'yxatida eng oxirida turishi shart."""

    async def connect(self):
        await self.close(code=4404)
