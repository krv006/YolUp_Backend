"""Bildirishnoma real-time push — chat/realtime.py bilan bir xil naqsh.

Yuborilgan zahoti har qabul qiluvchining shaxsiy WS guruhiga tarqatiladi
(badge/toast uchun). Channel layer sozlanmagan bo'lsa (testlarda) jimgina
o'tkazib yuboriladi.
"""
import json
import logging

from asgiref.sync import async_to_sync
from rest_framework.renderers import JSONRenderer

logger = logging.getLogger('apps')


def group_name(user_id) -> str:
    return f'notifications_{user_id}'


async def _send_all(layer, user_ids, payload) -> None:
    """Bitta event loop'da hammasiga (har foydalanuvchiga alohida `async_to_sync` qimmat edi)."""
    for user_id in user_ids:
        await layer.group_send(group_name(user_id), {'type': 'notification.new', 'notification': payload})


def broadcast_notification(notification, recipients) -> None:
    """Xato ko'tarilmaydi (log'ga yoziladi): bu `on_commit` zanjirining birinchi bo'g'ini, yiqilsa push va email ham
    ketmay qolardi."""
    try:
        from channels.layers import get_channel_layer

        from .serializers import NotificationSerializer

        layer = get_channel_layer()
        if layer is None:
            return
        payload = json.loads(JSONRenderer().render(NotificationSerializer(notification).data))
        async_to_sync(_send_all)(layer, [user.id for user in recipients], payload)
    except Exception:  # noqa: BLE001
        logger.exception('notification broadcast failed: %s', notification.pk)
