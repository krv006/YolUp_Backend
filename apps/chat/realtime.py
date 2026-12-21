"""Chat real-time broadcast — service qatlamidan channel layer'ga.

send_message (REST yoki WS orqali) har safar shu yerdan o'tadi: xabar
saqlangach xonaning WebSocket guruhiga tarqatiladi. Channel layer
sozlanmagan bo'lsa (masalan, ba'zi testlar) jimgina o'tkazib yuboriladi.
"""
import json
import logging

from asgiref.sync import async_to_sync
from rest_framework.renderers import JSONRenderer

logger = logging.getLogger('apps')


def _group_send(layer, group: str, event: dict) -> None:
    """Tarqatish xatosi (masalan Redis vaqtincha yo'q) saqlangan o'zgarishni 500'ga aylantirmasin va keyingi `on_commit`
    ishlarini (push, mention bildirishnomasi) to'xtatmasin."""
    try:
        async_to_sync(layer.group_send)(group, event)
    except Exception:  # noqa: BLE001
        logger.exception('chat broadcast failed (%s, %s)', group, event.get('type'))


def message_payload(message) -> dict:
    """Xabarni toza JSON'ga aylantiradi (UUID/datetime) — channel layer payload'i serializable bo'lishi shart."""
    from .serializers import MessageSerializer

    return json.loads(JSONRenderer().render(MessageSerializer(message).data))


def broadcast_message(message) -> None:
    from channels.layers import get_channel_layer

    from .consumers import group_name

    layer = get_channel_layer()
    if layer is None:
        return
    # Chaqiruvchi doim sync kontekstda (view yoki database_sync_to_async
    # worker thread'i) — async_to_sync xavfsiz.
    _group_send(layer, group_name(message.room_id), {
        'type': 'chat.message',
        'message': message_payload(message),
    })
    broadcast_activity(message)


def broadcast_comment(message) -> None:
    """Kanal posti ostida yangi izoh: xonadagilarga `{type:"channel_comment", post_id, comment_count, message}` (izoh asosiy
    lentaga `message` hodisasi bilan TUSHMAYDI). Xato xabar oqimini buzmasin."""
    import logging

    from .models import Message

    try:
        broadcast_event(message.room_id, {
            'type': 'channel_comment', 'post_id': str(message.thread_root_id),
            'comment_count': Message.objects.filter(thread_root_id=message.thread_root_id, deleted_at__isnull=True).count(),
            'message': message_payload(message),
        })
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').exception('channel_comment broadcast failed')


def notice_group(user_id) -> str:
    """Foydalanuvchining umumiy (`ws/notifications/`) ulanishlari — xona ochiq bo'lmasa ham ro'yxat/badge yangilanishi uchun."""
    from apps.notifications.realtime import group_name

    return group_name(user_id)


def broadcast_activity(message) -> None:
    """Yangi xabar haqida QISQA hodisa — xona a'zolarining (yuboruvchining o'zi va boshqa qurilmalari ham) umumiy
    `ws/notifications/` ulanishiga: `{type:"chat_activity", room, message_id, sender_id, created_at}`. Chat ro'yxati,
    o'qilmagan soni va sidebar badge'i shu bilan darhol yangilanadi. Xato xabar oqimini buzmaydi."""
    import logging

    from channels.layers import get_channel_layer

    from . import selectors

    layer = get_channel_layer()
    if layer is None:
        return
    try:
        event = json.loads(JSONRenderer().render({
            'type': 'chat_activity', 'room': str(message.room_id), 'message_id': str(message.id),
            'sender_id': str(message.sender_id) if message.sender_id else None, 'created_at': message.created_at,
        }))
        for user_id in {str(i) for i in selectors.member_ids(message.room)}:
            async_to_sync(layer.group_send)(notice_group(user_id), {'type': 'chat.signal', 'event': event})
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').exception('chat_activity broadcast failed')


class _AsUser:
    """Xona serializer'i `request.user` ga qarab yoziladi (nom, `other_user`, `can_write`...): har tomonga O'Z ko'rinishi."""

    def __init__(self, request, user):
        self._request = request
        self.user = user

    def build_absolute_uri(self, url):
        return self._request.build_absolute_uri(url) if self._request is not None else url


def broadcast_direct_room(room, reason: str, request=None) -> None:
    """Shaxsiy chat paydo bo'ldi yoki holati o'zgardi (2026-12-05): ikkala tomonning `ws/notifications/` ulanishiga
    `{type:"chat_room", reason, room}` — o'qituvchi yangi so'rovni, o'quvchi "qabul qilindi"ni sahifani yangilamasdan ko'radi.
    `reason`: `direct_request` | `direct_open` | `direct_accept` | `direct_block`. Xato asosiy amalni buzmaydi."""
    from channels.layers import get_channel_layer

    from .serializers import ChatRoomSerializer

    layer = get_channel_layer()
    if layer is None:
        return
    for user in (room.teacher, room.student):
        if user is None:
            continue
        try:
            data = ChatRoomSerializer(room, context={'request': _AsUser(request, user)}).data
            event = json.loads(JSONRenderer().render({'type': 'chat_room', 'reason': reason, 'room': data}))
            async_to_sync(layer.group_send)(notice_group(user.id), {'type': 'chat.signal', 'event': event})
        except Exception:  # noqa: BLE001
            logger.exception('chat_room broadcast failed (%s)', reason)


def announce_room_deleted(room) -> None:
    """Xona (kurs/klub guruhi yoki kanal) o'chirilyapti: tranzaksiya yakunlangach hamma a'zoga xabar beriladi, chat sahifani
    yangilamasdan yo'qoladi. A'zolar o'chirilgach aniqlab bo'lmaydi, shuning uchun O'CHIRISHDAN OLDIN chaqiriladi.

    - `ws/notifications/`: `{type:"chat_room_deleted", room, kind, course_id}` — chat (va guruhlar) ro'yxatidan olib tashlash uchun;
    - ochiq `ws/chat/<id>/`: `{type:"removed", reason:"room_deleted", room}`, keyin `4403` bilan yopiladi."""
    from django.db import transaction

    from . import selectors

    room_id, kind = str(room.id), room.kind
    course_id = str(room.course_id) if room.course_id else None
    user_ids = {str(i) for i in selectors.member_ids(room)}
    transaction.on_commit(lambda: _broadcast_room_deleted(room_id, kind, course_id, user_ids))


def _broadcast_room_deleted(room_id: str, kind: str, course_id, user_ids: set) -> None:
    from channels.layers import get_channel_layer

    from .consumers import group_name

    layer = get_channel_layer()
    if layer is None:
        return
    event = {'type': 'chat_room_deleted', 'room': room_id, 'kind': kind, 'course_id': course_id}
    for user_id in user_ids:
        _group_send(layer, notice_group(user_id), {'type': 'chat.signal', 'event': event})
    _group_send(layer, group_name(room_id), {'type': 'chat.room_deleted', 'room': room_id})


def announce_room_updated(room, request=None) -> None:
    """Guruh, klub yoki kanalning rasmi/nomi/tavsifi o'zgardi: tranzaksiya yakunlangach hamma a'zo (o'zgartirganning boshqa
    qurilmalari ham) sahifani yangilamasdan ko'radi. Qiymatlar yuborish paytida bazadan o'qiladi.

    - `ws/notifications/`: `{type:"chat_room_updated", room, kind, course_id, title, description, image}` — ro'yxatlar uchun;
    - ochiq `ws/chat/<id>/`: `{type:"room_updated", ...}` (e'lon rejimi ham ichida: eski mijoz uni shu hodisadan o'qiydi)."""
    from django.db import transaction

    room_id = room.id
    transaction.on_commit(lambda: _broadcast_room_updated(room_id, request))


def _broadcast_room_updated(room_id, request) -> None:
    from channels.layers import get_channel_layer

    from . import selectors
    from .models import ChatRoom

    layer = get_channel_layer()
    if layer is None:
        return
    try:
        room = ChatRoom.objects.select_related('course').get(pk=room_id)
        picture = room.image or (room.course.avatar if room.course_id else None)
        url = picture.url if picture else None
        data = {
            'kind': room.kind, 'course_id': str(room.course_id) if room.course_id else None,
            'title': room.course.title if room.course_id else room.title,
            'description': room.course.description if room.course_id else room.description,
            'image': request.build_absolute_uri(url) if url and request is not None else url,
            'allow_downloads': room.allow_downloads,
        }
        user_ids = {str(i) for i in selectors.member_ids(room)}
    except Exception:  # noqa: BLE001 — o'zgarish saqlangan, xabar yetmasa ham amal muvaffaqiyatli
        logger.exception('room_updated broadcast failed (%s)', room_id)
        return
    event = {'type': 'chat_room_updated', 'room': str(room_id), **data}
    for user_id in user_ids:
        _group_send(layer, notice_group(user_id), {'type': 'chat.signal', 'event': event})
    flags = {'announcement_only': room.announcement_only, 'announcement_mode': room.announcement_only}
    broadcast_event(room_id, {
        'type': 'room_updated', 'room': str(room_id), **data, **flags, 'payload': {'room_id': str(room_id), **data, **flags},
    })


def broadcast_events(room_id, *events: dict) -> None:
    """Bir o'zgarish uchun bir nechta hodisa (eski nom + yangi `{type, payload}` shakli)."""
    for event in events:
        broadcast_event(room_id, event)


def broadcast_user_event(user_id, event: dict) -> None:
    """Faqat bitta foydalanuvchining ochiq ulanishlariga (barcha qurilmalariga) — masalan "men uchun o'chirish" yoki
    o'qilganlikni qurilmalar o'rtasida sinxronlash."""
    from channels.layers import get_channel_layer

    from .consumers import user_group_name

    layer = get_channel_layer()
    if layer is None:
        return
    safe = json.loads(JSONRenderer().render(event))
    _group_send(layer, user_group_name(user_id), {'type': 'chat.event', 'event': safe})


def broadcast_event(room_id, event: dict) -> None:
    """Xonadagi hammaga umumiy hodisa (`read`, `message_updated`, `message_deleted`, `pinned`, `reaction`,
    `room_updated`) — `event['type']` o'zi mijozga boradi."""
    from channels.layers import get_channel_layer

    from .consumers import group_name

    layer = get_channel_layer()
    if layer is None:
        return
    safe = json.loads(JSONRenderer().render(event))
    _group_send(layer, group_name(room_id), {'type': 'chat.event', 'event': safe})


def _course_room_group(course_id):
    from .consumers import group_name
    from .models import ChatRoom

    room = ChatRoom.objects.filter(kind=ChatRoom.Kind.COURSE, course_id=course_id).first()
    return group_name(room.id) if room else None


def broadcast_lesson_live(lesson) -> None:
    """Dars LIVE bo'lganda — guruh chatga "jonli dars boshlandi" signali
    (Telegram uslubidagi guruh video chat chizig'i uchun)."""
    from channels.layers import get_channel_layer

    layer = get_channel_layer()
    if layer is None:
        return
    group = _course_room_group(lesson.course_id)
    if group is None:
        return
    _group_send(layer, group, {
        'type': 'chat.lesson_live',
        'lesson': {'id': str(lesson.id), 'title': lesson.title or lesson.course.title, 'room_name': lesson.room_name},
    })


def broadcast_lesson_ended(lesson) -> None:
    """Dars tugaganda — guruh chatga "jonli dars tugadi" signali."""
    from channels.layers import get_channel_layer

    layer = get_channel_layer()
    if layer is None:
        return
    group = _course_room_group(lesson.course_id)
    if group is None:
        return
    _group_send(layer, group, {
        'type': 'chat.lesson_ended',
        'lesson_id': str(lesson.id),
    })


def broadcast_member_removed(course_id, student_id) -> None:
    """O'quvchi kursdan (unenroll) chiqarilganda — guruh chatga signal.

    Ruxsat (can_read/can_write) faqat YANGI so'rovda tekshiriladi; o'quvchining
    ALLAQACHON ochiq WebSocket ulanishi buni o'zi bilmaydi. Shu event orqali
    consumer o'zini "bu men emasmi?" deb tekshirib, agar o'zi bo'lsa — ulanishni
    o'zi yopadi (apps.chat.consumers.ChatConsumer.chat_member_removed).
    """
    from .models import ChatRoom

    room_id = ChatRoom.objects.filter(kind=ChatRoom.Kind.COURSE, course_id=course_id).values_list('pk', flat=True).first()
    if room_id:
        broadcast_room_member_removed(room_id, student_id)


def broadcast_room_member_removed(room_id, user_id) -> None:
    """Istalgan xonadan (kurs guruhi yoki kanal) chiqarilgan odamning ochiq ulanishini yopadi."""
    from channels.layers import get_channel_layer

    from .consumers import group_name

    layer = get_channel_layer()
    if layer is not None:
        _group_send(layer, group_name(room_id), {'type': 'chat.member_removed', 'user_id': str(user_id)})
