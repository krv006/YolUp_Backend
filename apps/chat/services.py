"""Chat service layer — yozuvchi biznes-logika."""
import json
import logging
import uuid
from datetime import datetime, timezone as dt_timezone

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.core import audit
from apps.core.text import clean_text, parse_moment
from apps.lessons.models import Course

from . import attachments, contacts, presence, push, realtime, selectors
from .models import ChatRoom, Message, MessageAttachment, MessageHide, MessageReaction, PinnedMessage, RoomRead
from .serializers import member_row

logger = logging.getLogger('apps')

# UUID bo'lmagan id Django'da ValidationError beradi (500 emas, 400/404 qaytishi uchun)
BAD_ID = (ValueError, TypeError, DjangoValidationError)
MAX_TEXT = 4000
MAX_FORWARD = 50
MAX_BULK_DELETE = 100
MAX_EMOJIS_PER_MESSAGE = 20
MAX_VOICE_SECONDS = 5 * 60
MAX_MENTIONS = 20
MAX_FILES = 10
MAX_PINS = 20
MAX_TARGET_ROOMS = 10
SEARCH_LIMIT = 100
EPOCH = datetime(1970, 1, 1, tzinfo=dt_timezone.utc)


def ensure_course_room(course: Course) -> ChatRoom:
    """Kurs uchun guruh chat — yo'q bo'lsa yaratadi (kurs yaratilganda chaqiriladi)."""
    room, _created = ChatRoom.objects.get_or_create(
        kind=ChatRoom.Kind.COURSE, course=course,
    )
    return room


def _get_room(room_id) -> ChatRoom:
    try:
        return ChatRoom.objects.select_related('course', 'teacher', 'student').get(pk=room_id)
    except (ChatRoom.DoesNotExist, *BAD_ID):
        raise NotFound(_('Chat topilmadi.'))


def _readable_room(user: User, room_id) -> ChatRoom:
    room = _get_room(room_id)
    if not selectors.can_read(user, room):
        raise PermissionDenied(_("Bu chatga kirish huquqingiz yo'q."))
    return room


def _get_message(user: User, message_id) -> Message:
    """Xabar — foydalanuvchi o'qiy oladigan va unga ko'rinadigan (hamma/men uchun o'chirilmagan) bo'lsa."""
    try:
        message = Message.objects.select_related('room', 'room__course', 'sender').get(pk=message_id)
    except (Message.DoesNotExist, *BAD_ID):
        raise NotFound(_('Xabar topilmadi.'))
    if not selectors.can_read(user, message.room):
        raise PermissionDenied(_("Bu chatga kirish huquqingiz yo'q."))
    if message.deleted_at is not None or message.thread_root_id is not None or message.hides.filter(user=user).exists():
        raise NotFound(_('Xabar topilmadi.'))
    return message


def _id_list(values, field: str) -> list:
    """So'rovdagi id'lar ro'yxati (takrorlarsiz); ro'yxat bo'lmasa — 400."""
    if values in (None, ''):
        return []
    if not isinstance(values, (list, tuple, set)):
        raise ValidationError({field: _("Ro'yxat bo'lishi kerak.")})
    return list(dict.fromkeys(str(i) for i in values))


def _check_text(text: str) -> str:
    text = clean_text(text, 'text')
    if len(text) > MAX_TEXT:
        raise ValidationError({'text': _('Xabar juda uzun (maks. 4000 belgi).')})
    return text


def _find_reply(room: ChatRoom, reply_to_id):
    if not reply_to_id:
        return None
    try:
        return Message.objects.get(pk=reply_to_id, room=room, deleted_at__isnull=True)
    except (Message.DoesNotExist, *BAD_ID):
        raise ValidationError({'reply_to_id': _('Javob beriladigan xabar topilmadi.')}) from None


def _activate_direct(room: ChatRoom) -> bool:
    """O'qituvchi qarori bilan chatni ochadi. Farzandi unda o'qimaydigan kuzatuvchi ham javob yoza oladigan bo'ladi.
    Qaytaradi: biror narsa o'zgardimi."""
    changed = room.direct_status != ChatRoom.DirectStatus.ACTIVE
    room.direct_status, room.blocked_by = ChatRoom.DirectStatus.ACTIVE, None
    if (not room.teacher_opened and room.student.role == User.Role.PARENT
            and room.teacher_id not in contacts.children_teacher_ids(room.student)):
        room.teacher_opened = changed = True
    if changed:
        room.save(update_fields=['direct_status', 'blocked_by', 'teacher_opened', 'updated_at'])
    return changed


def _teacher_writes_in_direct(user: User, room: ChatRoom) -> None:
    """O'qituvchi o'z shaxsiy chatiga yozsa, chat ochiladi (2026-12-05): o'quvchining kutayotgan so'rovi qabul qilinadi,
    o'qituvchi o'zi bloklagan chat qayta ochiladi — `open_direct` bilan bir xil qaror (qaror o'qituvchiniki). Avval
    o'quvchi oldin so'rov yuborgan, keyin guruhga qo'shilgan bo'lsa, o'qituvchi "Chat hali ochiq emas" xatosiga tushardi.
    Spam chatni faqat admin ochadi."""
    if room.kind != ChatRoom.Kind.DIRECT or user.role != User.Role.TEACHER or not selectors.can_read(user, room):
        return
    if room.direct_status == ChatRoom.DirectStatus.SPAM or contacts.blocked_by_other(user, room):
        return
    if not _activate_direct(room):
        return
    audit.record(action='chat.direct_accept', actor=user, target=room, meta={'by': 'message'})
    # holat o'zgarishi ikkala tomon ro'yxatiga real vaqtda; alohida "qabul qilindi" bildirishnomasi yo'q — xabarning o'zi keladi
    transaction.on_commit(lambda: realtime.broadcast_direct_room(room, 'direct_accept', None))


def send_message_ex(
    *, user: User, room_id, text='', reply_to_id=None, client_message_id='', upload=None, uploads=None,
    message_type='', duration=None, waveform=None, mentions=None, thread_root_id=None, allow_download=True,
) -> tuple:
    """Xabar yuboradi (matn, bir yoki bir nechta fayl/rasm, ovoz). Qaytaradi: (xabar, yangi_yaratildimi). Bir xil
    `client_message_id` bilan qayta kelsa — avval yaratilgan xabar qaytadi (yangi_yaratildimi=False) va qayta tarqatilmaydi."""
    room = _get_room(room_id)
    _teacher_writes_in_direct(user, room)
    if thread_root_id:  # jim o'tkazilsa eski ilovadagi izoh kanal lentasiga post bo'lib tushardi
        raise ValidationError({'thread_root_id': _("Kanalda izoh yozish olib tashlangan.")})
    if room.kind == ChatRoom.Kind.CHANNEL and not selectors.can_write(user, room):
        raise PermissionDenied(_("Kanalga faqat o'qituvchi post yozadi."))
    elif not selectors.can_write(user, room):
        if room.kind == ChatRoom.Kind.DIRECT and room.direct_status != ChatRoom.DirectStatus.ACTIVE:
            raise PermissionDenied(_("Chat hali ochiq emas (so'rov qabul qilinmagan yoki bloklangan)."))
        raise PermissionDenied(_("Bu chatga yozish huquqingiz yo'q."))

    client_message_id = clean_text(client_message_id, 'client_message_id')
    if len(client_message_id) > 64:
        raise ValidationError({'client_message_id': _('Juda uzun (maks. 64 belgi).')})
    if client_message_id:
        existing = Message.objects.filter(room=room, sender=user, client_message_id=client_message_id).first()
        if existing is not None:
            return existing, False

    text = _check_text(text)
    reply = _find_reply(room, reply_to_id)
    mentioned = _find_mentions(room, user, mentions)
    files = ([upload] if upload is not None else []) + list(uploads or [])
    if len(files) > MAX_FILES:
        raise ValidationError({'files': _("Bir xabarda ko'pi bilan 10 ta fayl.")})
    if message_type == Message.Type.VOICE and len(files) > 1:
        raise ValidationError({'file': _('Ovozli xabarga bitta audio fayl biriktiriladi.')})
    infos = [attachments.inspect_upload(f, message_type if len(files) == 1 else '') for f in files]
    fields = dict(infos[0]) if infos else {}
    if infos and infos[0]['message_type'] == Message.Type.VOICE:
        try:
            seconds = int(duration)
        except (TypeError, ValueError):
            seconds = 0
        if not 0 < seconds <= MAX_VOICE_SECONDS:
            raise ValidationError({'duration': _("Ovozli xabar uchun davomiylik shart (1 soniyadan 5 daqiqagacha).")})
        fields['duration'] = seconds
        fields['waveform'] = attachments.clean_waveform(waveform)
    elif len(infos) > 1:  # hammasi rasm bo'lsa — rasm xabari, aks holda fayl xabari
        kinds = {info['message_type'] for info in infos}
        fields['message_type'] = kinds.pop() if len(kinds) == 1 and kinds <= {Message.Type.IMAGE, Message.Type.VIDEO} else Message.Type.FILE
    if not infos and message_type == Message.Type.VOICE:
        raise ValidationError({'file': _('Ovozli xabar uchun audio fayl kerak.')})
    if not text and not files:
        raise ValidationError({'text': _("Xabar bo'sh bo'lishi mumkin emas.")})

    try:
        with transaction.atomic():
            message = Message.objects.create(
                room=room, sender=user, text=text, reply_to=reply, client_message_id=client_message_id,
                file=files[0] if files else '', allow_download=allow_download or not files, **fields,
            )
            for index, (upload_file, info) in enumerate(zip(files, infos)):
                MessageAttachment.objects.create(
                    message=message,
                    # birinchi fayl allaqachon saqlangan — qayta yuklamaymiz, faqat nomiga ishora qilamiz
                    file=message.file.name if index == 0 else upload_file,
                    name=info['file_name'], mime=info['file_type'], size=info['file_size'],
                    page_count=info['page_count'], order=index,
                )
            room.save(update_fields=['updated_at'])  # xona ro'yxatda tepaga chiqsin
            if mentioned:
                message.mentions.set(mentioned)
            # Real-time: tranzaksiya muvaffaqiyatli yopilgandan KEYIN tarqatamiz (aks holda ulangan
            # client hali bazada yo'q xabarni ko'rishi mumkin)
            transaction.on_commit(lambda: realtime.broadcast_message(message))
            transaction.on_commit(lambda: push.schedule(message))  # chatda bo'lmaganlarga push (fonda)
            if mentioned:
                transaction.on_commit(lambda: _notify_mentions(message, mentioned))
    except IntegrityError:
        # bir vaqtda kelgan ikkita bir xil `client_message_id` — g'olibini qaytaramiz
        existing = Message.objects.filter(room=room, sender=user, client_message_id=client_message_id).first()
        if existing is None:
            raise
        return existing, False
    return message, True


def _find_mentions(room: ChatRoom, sender: User, raw) -> list:
    """`mentions` — eslatilgan foydalanuvchi id'lari (ro'yxat yoki JSON matn). Faqat chat a'zolari qoladi,
    o'zini eslatish e'tiborsiz; noto'g'ri id — 400."""
    if not raw:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = [raw]
    if not isinstance(raw, (list, tuple)):
        raise ValidationError({'mentions': _("Ro'yxat bo'lishi kerak.")})
    ids = []
    for item in raw:
        try:
            ids.append(str(uuid.UUID(str(item))))
        except (ValueError, TypeError, AttributeError):
            raise ValidationError({'mentions': _("Noto'g'ri foydalanuvchi id'si.")}) from None
    ids = list(dict.fromkeys(ids))
    if len(ids) > MAX_MENTIONS:
        raise ValidationError({'mentions': _("Bir xabarda ko'pi bilan 20 ta eslatma.")})
    members = {str(i) for i in selectors.member_ids(room)}
    return list(User.objects.filter(pk__in=[i for i in ids if i in members]).exclude(pk=sender.pk))


def _notify_mentions(message: Message, users: list) -> None:
    """Eslatilganga bildirishnoma (push ham) — ovozsiz qilingan chatda ham boradi. Xato xabar yuborishni buzmaydi."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    sender = message.sender
    name = sender.get_full_name() or sender.username
    snippet = (message.text or message.file_name)[:120]
    for user in users:
        try:
            send_notification(
                sender=sender, target_type=Notification.Target.USER, user_id=user.id, kind='mention',
                description=lambda: _('%(name)s sizni «%(chat)s» chatida eslatdi: %(snippet)s') % {'name': name, 'chat': message.room.title_for(user), 'snippet': snippet},
                link_type='chat_room', link_id=str(message.room_id),
            )
        except Exception:
            logger.exception('chat: eslatma bildirishnomasi yuborilmadi (message=%s, user=%s)', message.id, user.id)


def send_message(*, user: User, room_id, text='', **kwargs) -> Message:
    return send_message_ex(user=user, room_id=room_id, text=text, **kwargs)[0]


@transaction.atomic  # chaqiruvchi xatoni yutadi: savepoint bo'lmasa Postgres'da uning butun tranzaksiyasi buzilardi
def _create_assignment_card(assignment, sender: User | None = None) -> Message:
    room = ensure_course_room(assignment.course)
    message = Message.objects.create(
        room=room, sender=sender or assignment.course.teacher, text=assignment.title,
        message_type=Message.Type.ASSIGNMENT, assignment=assignment,
    )
    room.save(update_fields=['updated_at'])
    transaction.on_commit(lambda: realtime.broadcast_message(message))
    return message


def post_assignment_card(assignment) -> Message | None:
    """Vazifa berilganda kurs guruhiga vazifa kartasi (`message_type=assignment`) tushadi. Xato bo'lsa vazifa
    berishni to'xtatmaydi."""
    try:
        return _create_assignment_card(assignment)
    except Exception:
        logger.exception('chat: vazifa kartasini yaratib bo\'lmadi (assignment=%s)', getattr(assignment, 'id', None))
        return None


@transaction.atomic
def post_homework_message(*, user: User, room_id, assignment_id) -> Message:
    """O'qituvchi mavjud vazifani kurs chatiga qo'lda yuboradi (`type=homework`) — masalan eslatma sifatida qayta."""
    from apps.homework.models import Assignment

    room = _readable_room(user, room_id)
    if not selectors.is_room_teacher(user, room):
        raise PermissionDenied(_("Vazifa kartasini faqat kurs o'qituvchisi yuboradi."))
    try:
        assignment = Assignment.objects.select_related('course').get(pk=assignment_id, course_id=room.course_id)
    except (Assignment.DoesNotExist, *BAD_ID):
        raise ValidationError({'assignment_id': _('Vazifa bu guruhga tegishli emas yoki topilmadi.')}) from None
    if assignment.status != Assignment.Status.ACTIVE:
        raise ValidationError({'assignment_id': _("Vazifa hali e'lon qilinmagan.")})
    if assignment.assigned_students.exists():
        raise ValidationError({'assignment_id': _("Vazifa faqat ayrim o'quvchilarga berilgan, uni butun guruhga yuborib bo'lmaydi.")})
    message = _create_assignment_card(assignment, sender=user)
    # qo'lda qayta yuborilgan eslatma; yangi vazifadagi avtomatik karta uchun alohida bildirishnoma bor
    transaction.on_commit(lambda: push.schedule(message))
    return message


def _image_owner_room(teacher: User, room_id) -> ChatRoom:
    """Rasmini o'zgartirish mumkin bo'lgan xona: o'qituvchining guruhi (kurs chati) yoki o'z kanali."""
    room = _get_room(room_id)
    if room.kind == ChatRoom.Kind.COURSE and room.course.teacher_id == teacher.id:
        return room
    if room.kind == ChatRoom.Kind.CHANNEL and room.teacher_id == teacher.id:
        return room
    raise PermissionDenied(_("Faqat guruh o'qituvchisi yoki kanal egasi rasmni o'zgartira oladi."))


@transaction.atomic
def set_group_image(*, teacher: User, room_id, image, request=None) -> ChatRoom:
    """Guruh (kurs) yoki kanal rasmini o'rnatadi — faqat guruh o'qituvchisi / kanal egasi."""
    if not image:
        raise ValidationError({'image': _('Rasm fayli kerak.')})
    room = _image_owner_room(teacher, room_id)
    room.image = image
    room.save(update_fields=['image', 'updated_at'])
    if room.kind == ChatRoom.Kind.COURSE:
        # Kurs ro'yxatlari ham shu rasmni ko'rsatadi (`/courses/` -> `avatar`) — bir xil fayl
        from apps.lessons.models import Course

        Course.objects.filter(pk=room.course_id).update(avatar=room.image.name)
        room.course.avatar = room.image.name
    audit.record(
        action='chat.channel_image_set' if room.kind == ChatRoom.Kind.CHANNEL else 'chat.group_image_set',
        actor=teacher, target=room, request=request,
    )
    realtime.announce_room_updated(room, request)
    return room


@transaction.atomic
def remove_group_image(*, teacher: User, room_id, request=None) -> ChatRoom:
    """Rasmni olib tashlaydi (kanal/guruh)."""
    room = _image_owner_room(teacher, room_id)
    room.image = None
    room.save(update_fields=['image', 'updated_at'])
    if room.kind == ChatRoom.Kind.COURSE:
        from apps.lessons.models import Course

        Course.objects.filter(pk=room.course_id).update(avatar=None)
        room.course.avatar = None  # aks holda javobda (kurs rasmi zaxira sifatida) eski rasm qaytardi
    audit.record(action='chat.image_removed', actor=teacher, target=room, request=request)
    realtime.announce_room_updated(room, request)
    return room


# ---------------------------------------------------------------------------
# O'qilganlik
# ---------------------------------------------------------------------------
def _state(room: ChatRoom, user: User) -> RoomRead:
    """Foydalanuvchining shu xonadagi shaxsiy holati (o'qilgan vaqt, qadash, ovozsiz, yashirish)."""
    state, _created = RoomRead.objects.get_or_create(room=room, user=user, defaults={'last_read_at': EPOCH})
    return state


def mark_read(*, user: User, room: ChatRoom, up_to: Message | None = None) -> dict | None:
    """Xonani `up_to` xabarigacha (berilmasa — hozirgacha) o'qilgan deb belgilaydi. Faqat oldinga siljiydi.
    Yangi xabar o'qilgan bo'lsa WebSocket'ga `read` hodisasi tarqatiladi va u qaytariladi, aks holda None."""
    state = _state(room, user)
    target = up_to.created_at if up_to is not None else timezone.now()
    if target <= state.last_read_at:
        return None
    had_unread = room.messages.exclude(sender=user).filter(
        created_at__gt=state.last_read_at, created_at__lte=target, deleted_at__isnull=True,
    ).exists()
    state.last_read_at = target
    state.save(update_fields=['last_read_at', 'updated_at'])
    if not had_unread:
        return None
    last = room.messages.filter(created_at__lte=target).order_by('-created_at').values_list('id', flat=True).first()
    event = {
        'type': 'read', 'room': str(room.id), 'user_id': str(user.id),
        'last_message_id': str(last) if last else None, 'last_read_at': target,
    }
    sync = {'type': 'room_read', 'payload': {
        'room_id': str(room.id), 'user_id': str(user.id), 'last_read_message_id': event['last_message_id'],
    }}
    transaction.on_commit(lambda: realtime.broadcast_event(room.id, event))
    transaction.on_commit(lambda: realtime.broadcast_user_event(user.id, sync))  # boshqa qurilmalar uchun
    return event


def read_room(*, user: User, room_id, last_message_id=None) -> dict:
    """POST /rooms/{id}/read/ — `last_message_id` bo'lsa shu xabargacha, bo'lmasa hammasini o'qilgan deb belgilaydi."""
    room = _readable_room(user, room_id)
    up_to = None
    if last_message_id:
        try:
            up_to = Message.objects.get(pk=last_message_id, room=room)
        except (Message.DoesNotExist, *BAD_ID):
            raise ValidationError({'last_message_id': _('Xabar bu chatda topilmadi.')}) from None
    mark_read(user=user, room=room, up_to=up_to)
    return {'ok': True}


def peer_read_at(room: ChatRoom, user: User):
    """Boshqa a'zolar eng oxirgi o'qigan vaqt — o'z xabarlarimning `status`i uchun."""
    return RoomRead.objects.filter(room=room).exclude(user=user).aggregate(m=Max('last_read_at'))['m']


def peer_delivered_at(room: ChatRoom, user: User):
    """Suhbatdosh qurilmasi xabarlarni eng oxirgi qabul qilgan vaqt (faqat 1:1 chat) — `status: delivered` uchun."""
    if room.kind != ChatRoom.Kind.DIRECT:
        return None
    return RoomRead.objects.filter(room=room).exclude(user=user).aggregate(m=Max('last_delivered_at'))['m']


def _mark_delivered(room: ChatRoom, user: User, up_to) -> dict | None:
    """`last_delivered_at` ni `up_to` gacha oldinga suradi va yuboruvchiga `delivered` hodisasini tarqatadi."""
    state = _state(room, user)
    if state.last_delivered_at and state.last_delivered_at >= up_to:
        return None
    state.last_delivered_at = up_to
    state.save(update_fields=['last_delivered_at', 'updated_at'])
    last = room.messages.exclude(sender=user).filter(created_at__lte=up_to).order_by('-created_at').values_list('id', flat=True).first()
    event = {
        'type': 'delivered', 'room': str(room.id), 'user_id': str(user.id),
        'last_message_id': str(last) if last else None, 'last_delivered_at': up_to,
    }
    realtime.broadcast_event(room.id, event)
    return event


def deliver_message(*, user: User, message_id) -> dict | None:
    """Qabul qiluvchining qurilmasi xabarni oldi ("yetib bordi"). Faqat 1:1 chatda va faqat o'z xabari bo'lmaganda;
    guruhda bu belgi yo'q (har a'zoga yozuv va hodisa qimmat). Qaytaradi: tarqatilgan hodisa yoki None."""
    try:
        message = Message.objects.select_related('room').get(pk=message_id)
    except (Message.DoesNotExist, *BAD_ID):
        return None
    room = message.room
    if room.kind != ChatRoom.Kind.DIRECT or message.sender_id == user.id or not selectors.can_read(user, room):
        return None
    return _mark_delivered(room, user, message.created_at)


def deliver_room(*, user: User, room_id) -> dict | None:
    """Foydalanuvchi onlayn bo'lib xonaga ulandi — oflayn paytda kelgan hamma xabar "yetib bordi" bo'ladi."""
    try:
        room = ChatRoom.objects.get(pk=room_id)
    except (ChatRoom.DoesNotExist, *BAD_ID):
        return None
    if room.kind != ChatRoom.Kind.DIRECT or not selectors.can_read(user, room):
        return None
    newest = room.messages.exclude(sender=user).filter(deleted_at__isnull=True).order_by('-created_at').values_list('created_at', flat=True).first()
    return _mark_delivered(room, user, newest) if newest else None


# ---------------------------------------------------------------------------
# Suhbat holati (qadash / ovozsiz / yashirish) — faqat o'ziga ta'sir qiladi
# ---------------------------------------------------------------------------
def set_room_pinned(*, user: User, room_id, pinned: bool) -> None:
    room = _readable_room(user, room_id)
    state = _state(room, user)
    state.is_pinned = pinned
    state.save(update_fields=['is_pinned', 'updated_at'])


def set_room_muted(*, user: User, room_id, muted: bool, until=None) -> None:
    room = _readable_room(user, room_id)
    moment = None
    if muted and until:
        moment = parse_moment(until, 'until')
        if moment <= timezone.now():
            raise ValidationError({'until': _("Vaqt kelajakda bo'lishi kerak.")})
    state = _state(room, user)
    state.muted, state.muted_until = muted, moment
    state.save(update_fields=['muted', 'muted_until', 'updated_at'])


def hide_room(*, user: User, room_id) -> None:
    """Suhbat faqat shu foydalanuvchining ro'yxatidan yashiriladi (yangi xabar kelsa qaytadi). Guruh, klub yoki kanalning o'zi
    o'chmaydi: buning uchun `DELETE courses|clubs|chat/channels/<id>/` (`capabilities.delete_room`).
    Kursdagi a'zolikka ta'sir qilmaydi: u o'qituvchi/to'lov bilan boshqariladi."""
    room = _readable_room(user, room_id)
    state = _state(room, user)
    state.hidden_at = timezone.now()
    state.save(update_fields=['hidden_at', 'updated_at'])


# ---------------------------------------------------------------------------
# Qadalgan xabar, a'zolar
# ---------------------------------------------------------------------------
def _can_pin(user: User, room: ChatRoom) -> bool:
    return selectors.can_pin(user, room)


def pin_dict(pin: PinnedMessage) -> dict:
    message = pin.message
    name = message.sender.get_full_name() or message.sender.username
    return {
        'message_id': str(message.id), 'id': str(message.id), 'author_name': name, 'sender_name': name,
        'text': (message.text or message.file_name)[:200], 'message_type': message.message_type,
        'pinned_at': pin.created_at,
    }


def pin_rows(room: ChatRoom) -> list:
    return list(
        PinnedMessage.objects.filter(room=room, message__deleted_at__isnull=True)
        .select_related('message', 'message__sender').order_by('-created_at')
    )


def _pins_changed(room: ChatRoom) -> None:
    """Qadalganlar o'zgardi: eski (`pinned`, oxirgi qadalgan) va yangi (`room_pinned_changed`, hammasi) hodisa."""
    rows = [pin_dict(pin) for pin in pin_rows(room)]
    legacy = {'type': 'pinned', 'room': str(room.id), 'message': rows[0] if rows else None}
    new = {'type': 'room_pinned_changed', 'payload': {'room_id': str(room.id), 'pinned_messages': rows}}
    transaction.on_commit(lambda: realtime.broadcast_events(room.id, legacy, new))


def list_pins(*, user: User, room_id) -> list:
    room = _readable_room(user, room_id)
    return [pin_dict(pin) for pin in pin_rows(room)]


@transaction.atomic
def pin_message(*, user: User, room_id, message_id) -> ChatRoom:
    """Xabarni qadaydi (bir nechtasi mumkin, takror qadash xato emas). Guruhda faqat o'qituvchi, direct'da ikkala tomon."""
    room = _readable_room(user, room_id)
    if not _can_pin(user, room):
        raise PermissionDenied(_("Xabarni faqat o'qituvchi qadashi mumkin."))
    try:
        message = Message.objects.get(pk=message_id, room=room, deleted_at__isnull=True)
    except (Message.DoesNotExist, *BAD_ID):
        raise ValidationError({'message_id': _('Xabar bu chatda topilmadi.')}) from None
    _pin, created = PinnedMessage.objects.get_or_create(room=room, message=message, defaults={'pinned_by': user})
    if created:
        if PinnedMessage.objects.filter(room=room).count() > MAX_PINS:
            raise ValidationError({'message_id': _("Ko'pi bilan 20 ta xabar qadash mumkin.")})
        room.save(update_fields=['updated_at'])
        _pins_changed(room)
    return room


@transaction.atomic
def unpin_message(*, user: User, room_id, message_id=None) -> ChatRoom:
    """Qadashni olib tashlaydi. `message_id` berilmasa — eng oxirgi qadalgan (eski `DELETE pin/` shunday ishlaydi)."""
    room = _readable_room(user, room_id)
    if not _can_pin(user, room):
        raise PermissionDenied(_("Qadashni faqat o'qituvchi olib tashlashi mumkin."))
    pins = PinnedMessage.objects.filter(room=room)
    if message_id:
        try:
            pins = pins.filter(message_id=message_id)
        except BAD_ID:
            raise NotFound(_('Xabar topilmadi.')) from None
    else:
        pins = pins.filter(pk__in=PinnedMessage.objects.filter(room=room).order_by('-created_at').values('pk')[:1])
    deleted, _per_model = pins.delete()
    if deleted:
        room.save(update_fields=['updated_at'])
        _pins_changed(room)
    return room


class DownloadForbidden(PermissionDenied):
    default_code = 'download_forbidden'
    default_detail = _("Bu guruhda fayllarni faqat platforma ichida ko'rish mumkin.")

    @classmethod
    def for_message(cls, message: Message):
        if not message.allow_download:
            return cls(_("Faylni yuborgan odam yuklab olishni yopgan. Uni faqat platforma ichida ko'rish mumkin."))
        return cls()


@transaction.atomic
def set_allow_downloads(*, teacher: User, room_id, value: bool, request=None) -> None:
    """Guruh, klub yoki kanal: a'zolar fayl va rasmni qurilmasiga yuklab ola oladimi (faqat o'qituvchi / kanal egasi)."""
    room = _get_room(room_id)
    if not selectors.is_room_teacher(teacher, room):
        raise PermissionDenied(_("Guruh sozlamasini faqat kurs o'qituvchisi o'zgartira oladi."))
    if room.allow_downloads == value:
        return
    room.allow_downloads = value
    room.save(update_fields=['allow_downloads', 'updated_at'])
    audit.record(action='chat.downloads_set', actor=teacher, target=room, meta={'allow_downloads': value}, request=request)
    realtime.announce_room_updated(room, request)


def disable_announcement_mode(*, teacher: User, room_id, value: bool) -> None:
    """E'lon rejimi olib tashlangan (2026-12-19): guruhda hamma yozadi. Eski mijoz `false` yuborsa — o'zgarishsiz 200,
    `true` yuborsa — tushunarli xato (tugma "yoqildi" bo'lib ko'rinib, aslida ishlamay qolmasin)."""
    if not selectors.is_room_teacher(teacher, _get_room(room_id)):
        raise PermissionDenied(_("Guruh sozlamasini faqat kurs o'qituvchisi o'zgartira oladi."))
    if value:
        raise ValidationError({'announcement_mode': _("E'lon rejimi olib tashlangan: guruhda hamma yozishi mumkin.")})


def room_members(*, user: User, room_id, request=None, query: str = '') -> list:
    room = _readable_room(user, room_id)
    ids = selectors.member_ids(room)
    online = presence.online_ids(ids)
    users = User.objects.filter(pk__in=ids)
    from apps.core.text import search_term

    query = search_term(query)  # `@` yozilsa ham ishlaydi; bo'sh so'rov — hamma a'zo
    if query:  # @eslatish ro'yxati uchun: ism, familiya yoki login bo'yicha
        users = users.filter(
            Q(username__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query),
        )
    rows = [member_row(u, online, request) for u in users]
    # o'qituvchi birinchi, keyin onlayn, keyin ism bo'yicha
    rows.sort(key=lambda r: (r['role'] != User.Role.TEACHER, not r['is_online'], r['name'].lower()))
    return rows


# ---------------------------------------------------------------------------
# Xabar ustidagi amallar
# ---------------------------------------------------------------------------
@transaction.atomic
def set_message_download(*, user: User, message_id, value: bool, request=None) -> Message:
    """Yuborilgan faylning yuklab olish ruxsatini keyin o'zgartirish — faqat yuboruvchi. Xabar "tahrirlangan" bo'lib qolmaydi."""
    message = _get_message(user, message_id)
    if message.sender_id != user.id or message.kind != Message.Kind.USER:
        raise PermissionDenied(_("Yuklab olish ruxsatini faqat faylni yuborgan odam o'zgartira oladi."))
    if not message.file:
        raise ValidationError({'allow_download': _("Bu xabarda fayl yo'q.")})
    if message.allow_download != value:
        message.allow_download = value
        message.save(update_fields=['allow_download', 'updated_at'])
        audit.record(action='chat.message_download_set', actor=user, target=message, meta={'allow_download': value}, request=request)
        event = {'type': 'message_updated', 'message': realtime.message_payload(message)}
        transaction.on_commit(lambda: realtime.broadcast_events(message.room_id, event))
    return message


def edit_message(*, user: User, message_id, text: str) -> Message:
    message = _get_message(user, message_id)
    if message.sender_id != user.id or message.kind != Message.Kind.USER:
        raise PermissionDenied(_("Faqat o'z xabaringizni tahrirlay olasiz."))
    if message.message_type in (Message.Type.VOICE, Message.Type.ASSIGNMENT):
        raise ValidationError({'detail': _("Bu turdagi xabarni tahrirlab bo'lmaydi.")})
    if not selectors.can_edit(user, message.room, message):
        raise PermissionDenied(_("Bu chatga yozish huquqingiz yo'q."))
    text = _check_text(text)
    if not text and not message.file:
        raise ValidationError({'text': _("Xabar bo'sh bo'lishi mumkin emas.")})
    message.text = text
    message.edited_at = timezone.now()
    message.save(update_fields=['text', 'edited_at', 'updated_at'])
    legacy = {'type': 'message_updated', 'message': realtime.message_payload(message)}
    new = {'type': 'message_edited', 'payload': {
        'id': str(message.id), 'room_id': str(message.room_id), 'text': message.text, 'edited_at': message.edited_at,
    }}
    transaction.on_commit(lambda: realtime.broadcast_events(message.room_id, legacy, new))
    return message


def _can_delete_for_everyone(user: User, message: Message) -> bool:
    return message.sender_id == user.id or selectors.is_room_teacher(user, message.room)


@transaction.atomic
def delete_messages(*, user: User, ids: list, scope: str) -> int:
    """`scope='me'` — faqat o'zingizdan yashiriladi; `scope='everyone'` — hamma uchun o'chadi (o'z xabaringiz yoki
    kurs o'qituvchisi istalganini). Hammasi yoki hech biri: bitta xabarga huquq bo'lmasa — hech narsa o'chmaydi."""
    if scope not in ('me', 'everyone'):
        raise ValidationError({'scope': _("'me' yoki 'everyone' bo'lishi kerak.")})
    ids = list(dict.fromkeys(str(i) for i in ids or []))
    if not ids:
        raise ValidationError({'ids': _("Xabarlar ro'yxati bo'sh.")})
    if len(ids) > MAX_BULK_DELETE:
        raise ValidationError({'ids': _("Bir martada ko'pi bilan 100 ta xabar.")})
    messages = [_get_message(user, i) for i in ids]
    by_room: dict = {}
    for message in messages:
        by_room.setdefault(message.room, []).append(message)
    if scope == 'everyone':
        for message in messages:
            if not _can_delete_for_everyone(user, message):
                raise PermissionDenied(_("Bu xabarni hamma uchun o'chirish huquqingiz yo'q."))
        now = timezone.now()
        for room, room_messages in by_room.items():
            room_ids = [str(m.id) for m in room_messages]
            for message in room_messages:
                message.deleted_at = now
                message.save(update_fields=['deleted_at', 'updated_at'])
            if PinnedMessage.objects.filter(room=room, message__in=room_messages).delete()[0]:
                _pins_changed(room)
            legacy = {'type': 'message_deleted', 'room': str(room.id), 'ids': room_ids}
            new = {'type': 'messages_removed', 'payload': {'room_id': str(room.id), 'message_ids': room_ids, 'scope': 'everyone'}}
            transaction.on_commit(lambda r=room.id, a=legacy, b=new: realtime.broadcast_events(r, a, b))
    else:
        for message in messages:
            MessageHide.objects.get_or_create(message=message, user=user)
        for room, room_messages in by_room.items():  # faqat shu foydalanuvchining boshqa qurilmalariga
            event = {'type': 'messages_removed', 'payload': {
                'room_id': str(room.id), 'message_ids': [str(m.id) for m in room_messages], 'scope': 'me',
            }}
            transaction.on_commit(lambda e=event: realtime.broadcast_user_event(user.id, e))
    return len(messages)


@transaction.atomic
def room_file_names(room) -> set:
    """Xona xabarlariga biriktirilgan hamma fayl nomi (xonani o'chirishdan OLDIN olinadi)."""
    names = set(Message._base_manager.filter(room=room).exclude(file='').values_list('file', flat=True))
    names.update(MessageAttachment._base_manager.filter(message__room=room).values_list('file', flat=True))
    return {name for name in names if name}


def delete_unused_files(names: set) -> None:
    """Uzatilgan xabar asl faylning O'ZINI ishlatadi: boshqa yozuv ko'rsatib turgan fayl diskda qoladi. Fayl commit'dan
    keyin o'chadi — tranzaksiya bekor bo'lsa hech narsa yo'qolmaydi."""
    if not names:
        return
    used = set(Message._base_manager.filter(file__in=names).values_list('file', flat=True))
    used.update(MessageAttachment._base_manager.filter(file__in=names).values_list('file', flat=True))
    for name in names - used:
        transaction.on_commit(lambda n=name: default_storage.delete(n), robust=True)


@transaction.atomic  # bitta xabar rad etilsa (yoki xato chiqsa) oldingilari ham uzatilmay qoladi
def forward_messages(*, user: User, room_id, message_ids: list) -> list:
    """Xabarlarni (o'qiy oladigan chatlardan) `room_id` chatiga uzatadi — tartibi asl vaqt bo'yicha. Asl manba
    (xabar, muallif, chat) zanjir bo'ylab saqlanadi."""
    room = _get_room(room_id)
    if not selectors.can_write(user, room):
        raise PermissionDenied(_("Bu chatga yozish huquqingiz yo'q."))
    ids = _id_list(message_ids, 'message_ids')
    if not ids:
        raise ValidationError({'message_ids': _("Xabarlar ro'yxati bo'sh.")})
    if len(ids) > MAX_FORWARD:
        raise ValidationError({'message_ids': _("Bir martada ko'pi bilan 50 ta xabar.")})
    sources = sorted((_get_message(user, i) for i in ids), key=lambda m: m.created_at)
    created = []
    for source in sources:
        if source.kind != Message.Kind.USER or source.message_type == Message.Type.ASSIGNMENT:
            raise ValidationError({'message_ids': _("Tizim xabari va vazifa kartasini uzatib bo'lmaydi.")})
        if source.file and not selectors.can_download(user, source.room, source):
            raise DownloadForbidden.for_message(source)  # aks holda faylni o'z chatiga uzatib, o'sha yerdan yuklab olardi
        origin = source.forwarded_from_name or source.sender.get_full_name() or source.sender.username
        created.append(Message.objects.create(
            room=room, sender=user, text=source.text, file=source.file.name if source.file else '',
            message_type=source.message_type, file_name=source.file_name, file_type=source.file_type,
            file_size=source.file_size, page_count=source.page_count, duration=source.duration,
            waveform=source.waveform, allow_download=source.allow_download, forwarded_from_name=origin[:150],
            forwarded_from_message=source.forwarded_from_message or source.id,
            forwarded_from_author_id=source.forwarded_from_author_id or source.sender_id,
            forwarded_from_room=source.forwarded_from_room or source.room_id,
        ))
        for row in source.files.all():
            MessageAttachment.objects.create(
                message=created[-1], file=row.file.name, name=row.name, mime=row.mime, size=row.size,
                page_count=row.page_count, order=row.order,
            )
    room.save(update_fields=['updated_at'])
    for message in created:
        transaction.on_commit(lambda m=message: realtime.broadcast_message(m))
        transaction.on_commit(lambda m=message: push.schedule(m))
    return created


@transaction.atomic
def forward_to_rooms(*, user: User, message_ids: list, room_ids: list) -> list:
    """Xabarlarni bir nechta chatga uzatadi (hammasi yoki hech biri). Qaytaradi: yaratilgan xabarlar."""
    room_ids = _id_list(room_ids, 'target_room_ids')
    if not room_ids:
        raise ValidationError({'target_room_ids': _("Chatlar ro'yxati bo'sh.")})
    if len(room_ids) > MAX_TARGET_ROOMS:
        raise ValidationError({'target_room_ids': _("Bir martada ko'pi bilan 10 ta chatga.")})
    created = []
    for room_id in room_ids:
        created.extend(forward_messages(user=user, room_id=room_id, message_ids=message_ids))
    return created


def reactions_with_users(message: Message) -> list:
    """Hamma uchun bir xil ko'rinish (WebSocket): har emoji uchun soni va kimlar qo'ygani — `reacted`ni mijoz
    o'z id'si bo'yicha aniqlaydi."""
    grouped: dict = {}
    for reaction in MessageReaction.objects.filter(message=message).order_by('created_at'):
        grouped.setdefault(reaction.emoji, []).append(str(reaction.user_id))
    return [{'emoji': e, 'count': len(users), 'user_ids': users} for e, users in grouped.items()]


@transaction.atomic
def toggle_reaction(*, user: User, message_id, emoji: str, mode: str = 'toggle') -> list:
    """Reaksiya. `mode='add'` — qo'yadi (allaqachon bo'lsa o'zgarmaydi), `'remove'` — olib tashlaydi (yo'q bo'lsa
    o'zgarmaydi), `'toggle'` — bor bo'lsa olib tashlaydi, yo'q bo'lsa qo'yadi. Qaytaradi: reaksiyalar ro'yxati."""
    message = _get_message(user, message_id)
    emoji = clean_text(emoji, 'emoji')
    if not emoji or len(emoji) > 16 or emoji.isascii():  # emoji kamida bitta ASCII bo'lmagan belgidan iborat
        raise ValidationError({'emoji': _("Emoji noto'g'ri.")})
    existing = MessageReaction.objects.filter(message=message, user=user, emoji=emoji).first()
    changed, added = False, False
    if existing and mode in ('toggle', 'remove'):
        existing.delete()
        changed = True
    elif existing is None and mode in ('toggle', 'add'):
        distinct = MessageReaction.objects.filter(message=message).values('emoji').distinct().count()
        taken = MessageReaction.objects.filter(message=message, emoji=emoji).exists()
        if distinct >= MAX_EMOJIS_PER_MESSAGE and not taken:
            raise ValidationError({'emoji': _("Bu xabarga yana yangi emoji qo'shib bo'lmaydi.")})
        # ikki marta tez bosilsa parallel so'rov yozuvni allaqachon yaratgan bo'lishi mumkin
        _reaction, added = MessageReaction.objects.get_or_create(message=message, user=user, emoji=emoji)
        changed = added
    if changed:
        count = MessageReaction.objects.filter(message=message, emoji=emoji).count()
        legacy = {
            'type': 'reaction', 'room': str(message.room_id), 'message_id': str(message.id),
            'emoji': emoji, 'user_id': str(user.id), 'added': added, 'count': count,
        }
        new = {'type': 'message_reaction', 'payload': {
            'room_id': str(message.room_id), 'message_id': str(message.id), 'reactions': reactions_with_users(message),
        }}
        transaction.on_commit(lambda: realtime.broadcast_events(message.room_id, legacy, new))
    return reaction_list(message, user)


def reaction_list(message: Message, user: User) -> list:
    counts: dict = {}
    mine: set = set()
    for reaction in MessageReaction.objects.filter(message=message):
        counts[reaction.emoji] = counts.get(reaction.emoji, 0) + 1
        if reaction.user_id == user.id:
            mine.add(reaction.emoji)
    return [{'emoji': e, 'count': c, 'reacted': e in mine} for e, c in counts.items()]


def search_messages(*, user: User, room_id, q: str, limit=None, cursor=None) -> dict:
    """Qidiruv: `{total, items, next_cursor}`. Yangilari birinchi; `cursor` — oldingi sahifadagi oxirgi xabar id'si
    (undan eskilari qaytadi). Har natijaning `cursor`i — `?around=` bilan shu xabar atrofini ochish uchun."""
    room = _readable_room(user, room_id)
    q = clean_text(q, 'q')
    if not q:
        raise ValidationError({'q': _("Qidiruv so'zi kerak.")})
    try:
        size = max(1, min(int(limit or SEARCH_LIMIT), SEARCH_LIMIT))
    except (TypeError, ValueError):
        raise ValidationError({'limit': _("Son bo'lishi kerak.")}) from None
    qs = selectors.visible_messages(room, user).filter(text__icontains=q)
    total = qs.count()
    if cursor:
        try:
            anchor = Message.objects.get(pk=cursor, room=room)
        except (Message.DoesNotExist, *BAD_ID):
            raise ValidationError({'cursor': _('Xabar bu chatda topilmadi.')}) from None
        qs = qs.filter(created_at__lt=anchor.created_at)
    rows = list(qs.order_by('-created_at')[:size + 1])
    more = len(rows) > size
    rows = rows[:size]
    return {
        'total': total,
        'items': [{
            'id': str(m.id), 'message_id': str(m.id), 'cursor': str(m.id), 'text': m.text,
            'created_at': m.created_at, 'sender_name': m.sender.get_full_name() or m.sender.username,
        } for m in rows],
        'next_cursor': str(rows[-1].id) if more and rows else None,
    }


DIRECT_NOTICES = {
    # reason -> (bildirishnoma turi, kimga: 'teacher' | 'student', matn)
    'direct_request': ('chat.direct_request', 'teacher', _("{name} sizga shaxsiy chatda yozish uchun so'rov yubordi.")),
    'direct_open': ('chat.direct_open', 'student', _("{name} siz bilan shaxsiy chat ochdi.")),
    'direct_accept': ('chat.direct_accept', 'student', _("{name} yozish so'rovingizni qabul qildi. Endi yozishingiz mumkin.")),
}


def _notify_direct(room: ChatRoom, reason: str, actor: User, request=None) -> None:
    """Shaxsiy chat hodisasi bildirishnomalar ro'yxatiga ham yoziladi (web push, mobil push bilan). `block` uchun yo'q:
    bloklangan odamga xabar berilmaydi. Xato asosiy amalni buzmaydi."""
    notice = DIRECT_NOTICES.get(reason)
    if notice is None:
        return
    kind, side, text = notice
    recipient = room.teacher if side == 'teacher' else room.student
    if recipient is not None and recipient.pk == actor.pk:  # ikki o'qituvchi suhbatida ochgan odam ikkinchi tomonda ham turishi mumkin
        recipient = room.teacher
    if recipient is None or recipient.pk == actor.pk:
        return
    from apps.notifications.services import send_event

    try:
        send_event(
            sender=actor, recipients=[recipient], kind=kind,
            description=lambda: str(text).format(name=actor.get_full_name() or actor.username),
            link_type='chat_room', link_id=str(room.id), request=request,
            data={'room_id': str(room.id), 'reason': reason, 'user_id': str(actor.id)},
        )
    except Exception:  # noqa: BLE001
        logger.exception('chat: %s bildirishnomasi yuborilmadi (room=%s)', reason, room.id)


@transaction.atomic
def request_direct(*, student: User, teacher_ref: str, request=None) -> ChatRoom:
    """O'quvchi YOKI ota-ona o'qituvchiga direct so'rov yuboradi (parametr nomi `student` — eski mijozlar uchun).

    2026-11-10 qoidalari: o'quvchi ISTALGAN o'qituvchiga so'rov yubora oladi (avval faqat o'z o'qituvchisiga edi);
    ota-ona — faqat farzandining o'qituvchilariga. Blocklangan bo'lsa qayta so'rov yuborsa yana PENDING bo'ladi.
    Spam deb belgilangan chatga qayta so'rov yuborib bo'lmaydi (faqat admin ochadi).
    """
    from apps.accounts.services import find_by_username

    requester = student
    if requester.role not in (User.Role.STUDENT, User.Role.PARENT):
        raise PermissionDenied(_("Faqat o'quvchi yoki kuzatuvchi so'rov yuboradi."))
    teacher = User.objects.filter(role=User.Role.TEACHER, is_active=True)\
        .filter(pk=teacher_ref if _is_uuid(teacher_ref) else None).first() \
        or find_by_username(User.objects.filter(role=User.Role.TEACHER, is_active=True), teacher_ref)
    if teacher is None:
        raise NotFound(_("O'qituvchi topilmadi."))
    if requester.role == User.Role.PARENT and teacher.pk not in contacts.children_teacher_ids(requester):
        raise PermissionDenied(_("Faqat o'zingiz kuzatayotgan o'quvchining o'qituvchisiga yozish so'rovi yuborishingiz mumkin."))

    room, created = ChatRoom.objects.get_or_create(
        kind=ChatRoom.Kind.DIRECT, teacher=teacher, student=requester,
        defaults={'direct_status': ChatRoom.DirectStatus.PENDING},
    )
    if not created and room.direct_status == ChatRoom.DirectStatus.SPAM:
        raise PermissionDenied(_("Bu chat spam sifatida bloklangan. Uni faqat administrator ochishi mumkin."))
    changed = created
    if not created and room.direct_status == ChatRoom.DirectStatus.BLOCKED:
        room.direct_status = ChatRoom.DirectStatus.PENDING
        room.save(update_fields=['direct_status', 'updated_at'])
        changed = True
    audit.record(action='chat.direct_request', actor=requester, target=room, request=request)
    if changed:  # o'qituvchi yangi so'rovni sahifani yangilamasdan ko'rsin
        transaction.on_commit(lambda: realtime.broadcast_direct_room(room, 'direct_request', request))
        _notify_direct(room, 'direct_request', requester, request)
    return room


@transaction.atomic
def open_direct(*, teacher: User, user_id, request=None) -> ChatRoom:
    """O'qituvchi istalgan o'quvchi, kuzatuvchi yoki boshqa o'qituvchi bilan so'rovsiz chat ochadi: mavjud xonani
    qaytaradi yoki darhol ACTIVE xona yaratadi (kutayotgan/bloklangan xonani ham ACTIVE qiladi — qaror o'qituvchiniki).
    Spam deb belgilangan chatni faqat admin ochadi.

    Ota-ona farzandi va farzandining o'qituvchisi bilan, o'quvchi esa o'z kuzatuvchisi bilan ham ochadi (2026-12-20)"""
    if teacher.role not in (User.Role.TEACHER, User.Role.PARENT, User.Role.STUDENT):
        raise PermissionDenied(_("Bu foydalanuvchiga yozib bo'lmaydi."))
    other = User.objects.filter(pk=user_id if _is_uuid(user_id) else None, is_active=True).first()
    if other is None:
        raise NotFound(_('Foydalanuvchi topilmadi.'))
    if other.role == User.Role.TEACHER:  # ikkalasi bir vaqtda ochsa ham bitta xona bo'lsin (juftlik ikki tartibda yozilishi mumkin)
        list(User.objects.select_for_update().filter(pk__in=(teacher.pk, other.pk)).order_by('pk').values_list('pk'))
    room = contacts.room_between(teacher.pk, other.pk)
    if room is not None and room.direct_status == ChatRoom.DirectStatus.SPAM:
        raise PermissionDenied(_("Bu chat spam sifatida bloklangan. Uni faqat administrator ochishi mumkin."))
    if contacts.blocked_by_other(teacher, room):
        raise PermissionDenied(_("Bu o'qituvchi siz bilan chatni bloklagan."))
    if contacts.can_message(teacher, other, room) != contacts.WRITE:
        raise PermissionDenied(_("Bu foydalanuvchiga yozib bo'lmaydi."))
    created = False
    if room is None:
        # xonaning `teacher` tomoni: o'qituvchi, oila suhbatida — ota-ona
        owner, member = teacher, other
        if teacher.role != User.Role.TEACHER and (other.role == User.Role.TEACHER or teacher.role == User.Role.STUDENT):
            owner, member = other, teacher
        room, created = ChatRoom.objects.get_or_create(
            kind=ChatRoom.Kind.DIRECT, teacher=owner, student=member,
            defaults={'direct_status': ChatRoom.DirectStatus.ACTIVE},
        )
    # yopiq chatni qayta ochish — faqat o'qituvchining qarori
    changed = (teacher.role == User.Role.TEACHER and _activate_direct(room)) or created
    audit.record(action='chat.direct_open', actor=teacher, target=room, request=request)
    if changed:
        transaction.on_commit(lambda: realtime.broadcast_direct_room(room, 'direct_open', request))
        _notify_direct(room, 'direct_open', teacher, request)
    return room


def _is_uuid(value) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


@transaction.atomic
def respond_direct(*, teacher: User, room_id, action: str, request=None) -> ChatRoom:
    """O'qituvchi so'rovga javob beradi: accept -> ACTIVE, block -> BLOCKED.

    Ochiq chatni ham istalgan payt block qila oladi.
    """
    room = _get_room(room_id)
    # ikki o'qituvchi suhbatida ikkala tomon ham bloklay oladi
    mine = (room.teacher_id == teacher.id and not contacts.is_family(room)) or (room.student_id == teacher.id and teacher.role == User.Role.TEACHER)
    if room.kind != ChatRoom.Kind.DIRECT or not mine:
        raise PermissionDenied(_("Bu so'rov sizga tegishli emas."))
    if room.direct_status == ChatRoom.DirectStatus.SPAM:
        raise PermissionDenied(_("Bu chat spam sifatida bloklangan. Uni faqat administrator ochishi mumkin."))
    if contacts.blocked_by_other(teacher, room):
        raise PermissionDenied(_("Bu o'qituvchi siz bilan chatni bloklagan."))
    was_active = room.direct_status == ChatRoom.DirectStatus.ACTIVE
    if action == 'accept':
        _activate_direct(room)  # farzandi unda o'qimaydigan kuzatuvchi ham javob yoza oladigan bo'ladi
    elif action == 'block':
        room.direct_status, room.blocked_by = ChatRoom.DirectStatus.BLOCKED, teacher
    else:
        raise ValidationError({'action': _("accept yoki block bo'lishi kerak.")})
    room.save(update_fields=['direct_status', 'blocked_by', 'updated_at'])
    audit.record(action=f'chat.direct_{action}', actor=teacher, target=room, request=request)
    transaction.on_commit(lambda: realtime.broadcast_direct_room(room, f'direct_{action}', request))
    if action == 'accept' and not was_active:
        _notify_direct(room, 'direct_accept', teacher, request)
    return room
