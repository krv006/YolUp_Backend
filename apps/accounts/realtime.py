"""Profil o'zgarganda (rasm, ism, login) hamma ochiq ekran sahifani yangilamasdan almashadi (2026-12-19).

`ws/notifications/` ga `{type:"user_updated", user:{id, username, first_name, last_name, name, role, avatar}}` — o'zining HAMMA
qurilmasiga va bu odamni ro'yxatida ko'radiganlarga. Faqat ular shundoq ham ko'radigan maydonlar (telefon, email, bio YO'Q).
"""
import logging

from asgiref.sync import async_to_sync
from django.db import transaction

from .models import ParentChildLink, User

logger = logging.getLogger('apps')

SHOWN_FIELDS = frozenset({'avatar', 'username', 'first_name', 'last_name'})


def announce_user_updated(user: User, request=None) -> None:
    """Saqlangandan keyin chaqiriladi; tranzaksiya yakunlangach fonda tarqatiladi (katta guruhda so'rov kutib qolmasin)."""
    from apps.core import background

    url = user.avatar.url if user.avatar else None
    data = {
        'id': str(user.pk), 'username': user.username, 'first_name': user.first_name, 'last_name': user.last_name,
        'name': user.get_full_name() or user.username, 'role': user.role,
        'avatar': request.build_absolute_uri(url) if url and request is not None else url,
    }
    transaction.on_commit(lambda: background.run(_broadcast, user.pk, data))


def audience(user_id) -> set:
    """Bu odamni o'z ekranida ko'radiganlar: o'zi, umumiy guruh/klub/kanal a'zolari, shaxsiy chat tarafi va bog'langan oila."""
    from apps.chat.models import ChatRoom, RoomMember
    from apps.lessons.models import Course, Enrollment

    approved = Enrollment.objects.filter(status=Enrollment.Status.APPROVED)
    mine = approved.filter(student_id=user_id).values('course_id')
    courses = set(Course.objects.filter(teacher_id=user_id).values_list('id', flat=True))
    courses |= set(Course.objects.filter(pk__in=mine).values_list('id', flat=True))  # `objects`: o'chirilgan guruhlarsiz

    direct = ChatRoom.objects.filter(
        kind=ChatRoom.Kind.DIRECT, direct_status__in=(ChatRoom.DirectStatus.ACTIVE, ChatRoom.DirectStatus.PENDING))
    channels = ChatRoom.objects.filter(kind=ChatRoom.Kind.CHANNEL)
    channel_ids = set(channels.filter(teacher_id=user_id).values_list('id', flat=True))
    channel_ids |= set(RoomMember.objects.filter(user_id=user_id).values_list('room_id', flat=True))
    family = ParentChildLink.objects.exclude(status=ParentChildLink.Status.DECLINED)

    found = {user_id}
    for ids in (
        Course.objects.filter(pk__in=courses).values_list('teacher_id', flat=True),
        approved.filter(course_id__in=courses).values_list('student_id', flat=True),
        direct.filter(teacher_id=user_id).values_list('student_id', flat=True),
        direct.filter(student_id=user_id).values_list('teacher_id', flat=True),
        channels.filter(pk__in=channel_ids).values_list('teacher_id', flat=True),
        RoomMember.objects.filter(room_id__in=channel_ids).values_list('user_id', flat=True),
        family.filter(parent_id=user_id).values_list('student_id', flat=True),
        family.filter(student_id=user_id).values_list('parent_id', flat=True),
    ):
        found.update(ids)
    found.discard(None)
    return found


async def _send_all(layer, groups, event) -> None:
    for group in groups:
        await layer.group_send(group, {'type': 'chat.signal', 'event': event})


def _broadcast(user_id, data: dict) -> None:
    from channels.layers import get_channel_layer

    from apps.notifications.realtime import group_name

    layer = get_channel_layer()
    if layer is None:
        return
    try:
        async_to_sync(_send_all)(layer, [group_name(i) for i in audience(user_id)], {'type': 'user_updated', 'user': data})
    except Exception:  # noqa: BLE001 — profil saqlangan, xabar yetmasa ham amal muvaffaqiyatli
        logger.exception('user_updated broadcast failed: %s', user_id)
