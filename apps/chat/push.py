"""Chat xabarlari uchun push (brauzer va mobil).

Qoidalar:
  - yuboruvchining o'ziga va SHU chatni hozir ochib turgan a'zoga push yo'q;
  - telefonga qolgan hammaga boradi, ilova boshqa sahifada ochiq bo'lsa ham (2026-12-24, Telegramdagidek);
  - brauzerga faqat oflayn a'zoga;
  - `notify_messages=false` bo'lgan yoki shu suhbatni ovozsiz qilgan (`muted`, muddati o'tmagan) a'zoga yo'q;
  - @eslatilganga alohida `mention` bildirishnomasi boradi — bu yerdan ikkinchi push yuborilmaydi;
  - bir a'zoga bir suhbatdan: brauzerga 30, telefonga 3 soniyada ko'pi bilan bitta (telefonda bir suhbatning
    xabarlari bitta bildirishnomada yangilanib turadi);
  - push bildirishnomalar ro'yxatiga yozilmaydi (bazada `Notification` qatori yaratilmaydi) — faqat qurilmaga boradi.
Hammasi fonda bajariladi; xato xabar yuborishni hech qachon buzmaydi.
"""
import logging
import uuid

from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User
from apps.core import background

from . import presence, selectors
from .models import ChatRoom, Message, RoomRead

logger = logging.getLogger('apps')

THROTTLE_SECONDS = 30
MOBILE_THROTTLE_SECONDS = 3
MAX_RECIPIENTS = 300

_PLACEHOLDERS = {
    Message.Type.VOICE: ('🎤', _('Ovozli xabar')),
    Message.Type.IMAGE: ('📷', _('Rasm')),
    Message.Type.VIDEO: ('🎬', _('Video')),
    Message.Type.FILE: ('📎', _('Fayl')),
}


def schedule(message: Message) -> None:
    """Xabar saqlangandan keyin chaqiriladi (`transaction.on_commit`)."""
    background.run(_send, message.id)


def _body(message: Message, sender_name: str, group: bool) -> str:
    text = (message.text or '').strip().replace('\n', ' ')
    icon, label = _PLACEHOLDERS.get(message.message_type, _PLACEHOLDERS[Message.Type.FILE])
    snippet = text[:120] or f'{icon} {label}'
    return f'{sender_name}: {snippet}' if group else snippet


def recipients_for(message: Message) -> list:
    """Push olishi kerak bo'lgan a'zolar (yuqoridagi qoidalar bo'yicha), throttle'siz."""
    room = message.room
    ids = {str(i) for i in selectors.member_ids(room)} - {str(message.sender_id)}
    if not ids:
        return []
    watching = presence.viewing_ids(ids, room.id)
    if watching:  # "push kelmadi" shikoyatini logdan hal qilish uchun (2026-12-24)
        logger.info('chat push: xabar=%s xona=%s chatni ochib turibdi=%s', message.pk, room.pk, ','.join(sorted(watching)))
    ids -= watching
    ids -= {str(u.id) for u in message.mentions.all()}
    if not ids:
        return []
    now = timezone.now()
    muted = RoomRead.objects.filter(room=room, user_id__in=ids, muted=True).filter(
        Q(muted_until__isnull=True) | Q(muted_until__gt=now),
    ).values_list('user_id', flat=True)
    ids -= {str(i) for i in muted}
    users = list(User.objects.filter(pk__in=ids, is_active=True, notify_messages=True)[:MAX_RECIPIENTS + 1])
    if len(users) > MAX_RECIPIENTS:
        logger.warning("chat push: xona %s da oluvchilar %d tadan ko'p, qolganlariga yuborilmaydi", room.pk, MAX_RECIPIENTS)
    return users[:MAX_RECIPIENTS]


def _send(message_id) -> None:
    from apps.notifications.models import Notification
    from apps.notifications.services import language_of, send_mobile_push, send_web_push

    message = (
        Message.objects.select_related('room', 'room__course', 'sender')
        .filter(pk=message_id, deleted_at__isnull=True, kind=Message.Kind.USER).first()
    )
    if message is None:
        return
    room = message.room
    recipients = recipients_for(message)
    online = presence.online_ids([u.id for u in recipients])
    mobile = [u for u in recipients if cache.add(f'chat:push:m:{room.id}:{u.id}', 1, MOBILE_THROTTLE_SECONDS)]
    web = [
        u for u in recipients
        if str(u.id) not in online and cache.add(f'chat:push:{room.id}:{u.id}', 1, THROTTLE_SECONDS)
    ]
    if not mobile and not web:
        return
    sender = message.sender
    sender_name = (sender.get_full_name() or sender.username) if sender else 'Chat'
    group = room.kind in (ChatRoom.Kind.COURSE, ChatRoom.Kind.CHANNEL)
    title = (room.course.title if room.kind == ChatRoom.Kind.COURSE else room.title) if group else sender_name
    bodies = {}  # media yozuvi har oluvchining tilida (`notifications.services.text_for`)
    for lang in {language_of(u) for u in mobile + web} | {settings.LANGUAGE_CODE}:
        with translation.override(lang):
            bodies[lang] = _body(message, sender_name, group)
    note = Notification(
        id=uuid.uuid4(), description=bodies[settings.LANGUAGE_CODE], data={'i18n': bodies}, kind='chat_message',
        link_type='chat_room', link_id=str(room.id),
    )
    if web:
        send_web_push(note, web, title=title)
    if mobile:
        send_mobile_push(note, mobile, title=title, tag=f'chat:{room.id}')
