"""Voice (guruh ichidagi ovozli suhbat) service qatlami."""
import asyncio
import logging
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from livekit.api import AccessToken, LiveKitAPI, ServerError, ServerErrorCode, VideoGrants
from livekit.protocol.models import ParticipantPermission, TrackSource
from livekit.protocol.room import DeleteRoomRequest, RoomParticipantIdentity, UpdateParticipantRequest
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.core import audit, background
from apps.core.limits import clean_uuid_list
from apps.core.text import search_term
from apps.lessons.models import Course, Enrollment

from .models import VoiceHand, VoiceRoom, VoiceRoomJoinRequest, VoiceRoomParticipant

_ENROLLED = Enrollment.Status.APPROVED


def livekit_http_url() -> str:
    """Server-server chaqiriqlar manzili (`LIVEKIT_API_URL`, bo'lmasa `LIVEKIT_URL` dan)."""
    return getattr(settings, 'LIVEKIT_API_URL', '') or settings.LIVEKIT_URL.replace('wss://', 'https://').replace('ws://', 'http://')


def _livekit(what: str, method: str, message) -> None:
    """LiveKit xona amali. Xona/ishtirokchi yo'q bo'lsa maqsadga erishilgan; boshqa xato logga yoziladi, asosiy amal saqlangan."""
    async def call():
        client = LiveKitAPI(url=livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET)
        try:
            await getattr(client.room, method)(message)
        finally:
            await client.aclose()

    try:
        asyncio.run(call())
    except Exception as exc:  # noqa: BLE001
        if not (isinstance(exc, ServerError) and exc.code == ServerErrorCode.NOT_FOUND):
            logging.getLogger('apps').warning('ovozli xona: %s bajarilmadi', what, exc_info=True)


def _put_out(room: VoiceRoom, user_id) -> None:
    """A'zoni xonadan chiqaradi (ichkarida bo'lsa LiveKit'dan ham), qo'lini tushiradi; xona bo'shab qolsa yopiladi."""
    _livekit("o'quvchini chiqarish", 'remove_participant', RoomParticipantIdentity(room=room.room_name, identity=f'user-{user_id}'))
    VoiceHand.objects.filter(room=room, user_id=user_id).delete()
    if VoiceRoomParticipant.objects.filter(room=room, user_id=user_id, left_at__isnull=True).update(left_at=timezone.now()):
        _maybe_close_if_empty(room.id)


def leave_live_rooms(*, course_id, student_id) -> None:
    """Guruhdan chiqarilgan o'quvchini shu guruhning ovozli xonasidan ham chiqaradi (tokeni 4 soat amal qiladi)."""
    for room in VoiceRoom.objects.filter(course_id=course_id, status=VoiceRoom.Status.LIVE):
        _put_out(room, student_id)


def _is_enrolled(course: Course, user: User) -> bool:
    return Enrollment.objects.filter(course=course, student=user, status=_ENROLLED).exists()


def _is_member(course: Course, user: User) -> bool:
    return course.teacher_id == user.id or _is_enrolled(course, user)


def _is_owner_or_teacher(room: VoiceRoom, user: User) -> bool:
    return user.id == room.created_by_id or user.id == room.course.teacher_id


def _name(user: User) -> str:
    return user.get_full_name() or user.username


def _notify(*, room: VoiceRoom, sender: User, user_ids, kind: str, text) -> None:
    """Xona hodisasi haqida bildirishnoma (WS + push), tranzaksiyadan keyin. Xato asosiy amalni to'xtatmaydi."""
    user_ids = [i for i in dict.fromkeys(user_ids) if i != sender.id]
    data = {'room_id': str(room.id), 'course_id': str(room.course_id), 'access_mode': room.access_mode}

    def send():
        from apps.notifications.services import send_event

        try:
            send_event(
                sender=sender, recipients=list(User.objects.filter(pk__in=user_ids, is_active=True)), kind=kind, description=text,
                data=data, link_type='voice_room', link_id=str(room.id),
            )
        except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
            logging.getLogger('apps').warning('%s bildirishnomasi yuborilmadi', kind, exc_info=True)

    if user_ids:
        transaction.on_commit(send)


def _announce_room(room: VoiceRoom, sender: User) -> None:
    """Guruh a'zolariga: xona ochildi yoki belgilangan vaqtga rejalashtirildi."""
    members = [room.course.teacher_id, *Enrollment.objects.filter(course=room.course, status=_ENROLLED).values_list('student_id', flat=True)]
    names = {'title': room.title or room.course.title, 'course': room.course.title}
    if room.status == VoiceRoom.Status.SCHEDULED:
        kind, names['time'] = 'voice.scheduled', timezone.localtime(room.scheduled_at).strftime('%d.%m.%Y %H:%M')
        text = lambda: _("«%(course)s»: «%(title)s» ovozli suhbati %(time)s da boshlanadi.") % names
    else:
        kind, text = 'voice.opened', lambda: _("«%(course)s»: «%(title)s» ovozli suhbati boshlandi.") % names
    _notify(room=room, sender=sender, user_ids=members, kind=kind, text=text)


def _hand_dict(hand: VoiceHand) -> dict:
    return {
        'user_id': str(hand.user_id), 'name': hand.user.get_full_name() or hand.user.username,
        'status': hand.status, 'raised_at': hand.created_at,
    }


def _may_enter(room: VoiceRoom, user: User) -> bool:
    """Taklif bilan kiriladigan xonaga faqat egasi/o'qituvchi yoki so'rovi tasdiqlangan a'zo kiradi."""
    if room.access_mode != VoiceRoom.AccessMode.INVITE_ONLY or _is_owner_or_teacher(room, user):
        return True
    return VoiceRoomJoinRequest.objects.filter(room=room, user=user, status=VoiceRoomJoinRequest.Status.APPROVED).exists()


def may_stay(room: VoiceRoom, user: User) -> bool:
    """Jonli xonada turishga haqli: guruh a'zosi va (taklif bilan kiriladigan xonada) tasdiqlangan."""
    return _is_member(room.course, user) and _may_enter(room, user)


def may_speak(room: VoiceRoom, user: User) -> bool:
    """Mikrofon ochishga haqlimi: ochiq tartibda hamma, aks holda egasi/o'qituvchi yoki qo'liga ruxsat berilgan a'zo."""
    if room.speak_mode == VoiceRoom.SpeakMode.OPEN or _is_owner_or_teacher(room, user):
        return True
    return VoiceHand.objects.filter(room=room, user=user, status=VoiceHand.Status.ALLOWED).exists()


def speaking_update(room_name: str, identity: str, allowed: bool) -> UpdateParticipantRequest:
    """LiveKit'da ichkaridagi ishtirokchining gapirish ruxsati (tinglash har doim ochiq)."""
    return UpdateParticipantRequest(room=room_name, identity=identity, permission=ParticipantPermission(
        can_subscribe=True, can_publish=allowed, can_publish_data=True,
        can_publish_sources=[TrackSource.MICROPHONE] if allowed else [],
    ))


def _set_speaking(room_name: str, user_ids: list, allowed: bool) -> None:
    for user_id in user_ids:
        _livekit('gapirish ruxsati', 'update_participant', speaking_update(room_name, f'user-{user_id}', allowed))


def _speaking_after_commit(room: VoiceRoom, user_ids: list, allowed: bool) -> None:
    name = room.room_name
    if user_ids:
        transaction.on_commit(lambda: background.run(_set_speaking, name, user_ids, allowed))


@transaction.atomic
def set_speak_mode(*, user: User, room_id, speak_mode, request=None) -> VoiceRoom:
    """Egasi suhbat davomida tartibni almashtiradi: ichkaridagi o'quvchilarning mikrofoni darhol yopiladi yoki ochiladi."""
    room = _get_room(room_id)
    if not _is_owner_or_teacher(room, user):
        raise PermissionDenied(_("Gapirish tartibini faqat xona egasi o'zgartiradi."))
    if not isinstance(speak_mode, str) or speak_mode not in VoiceRoom.SpeakMode.values:
        raise ValidationError({'speak_mode': _("Qiymat `open` yoki `raise_hand` bo'lishi kerak.")})
    if room.status == VoiceRoom.Status.ENDED:
        raise ValidationError(_('Bu xona yopilgan.'))
    if room.speak_mode == speak_mode:
        return room
    room.speak_mode = speak_mode
    room.save(update_fields=['speak_mode', 'updated_at'])
    closing = speak_mode == VoiceRoom.SpeakMode.RAISE_HAND
    if closing:  # oldingi ruxsatlar eskirgan: hamma qaytadan so'raydi
        room.hands.filter(status=VoiceHand.Status.ALLOWED).delete()
    inside = room.participants.filter(left_at__isnull=True).exclude(user_id__in=[room.created_by_id, room.course.teacher_id])
    _speaking_after_commit(room, list(inside.values_list('user_id', flat=True)), not closing)
    audit.record(action='voice.speak_mode', actor=user, target=room, meta={'speak_mode': speak_mode}, request=request)
    return room


def raise_hand(*, user: User, room_id) -> dict:
    room = _get_room(room_id)
    if room.status != VoiceRoom.Status.LIVE:
        raise ValidationError({'detail': _('Xona hozir jonli emas.')})
    if not _is_member(room.course, user):
        raise PermissionDenied(_("Bu xonaga kirish huquqingiz yo'q."))
    if not _may_enter(room, user):
        raise PermissionDenied(_("Bu xonaga kirish uchun avval so'rov yuboring va tasdiqlanishini kuting."))
    hand, _created = VoiceHand.objects.get_or_create(room=room, user=user)
    speaking = room.speak_mode == VoiceRoom.SpeakMode.RAISE_HAND and hand.status == VoiceHand.Status.ALLOWED
    if hand.status != VoiceHand.Status.RAISED and not speaking:
        hand.status = VoiceHand.Status.RAISED
        hand.save(update_fields=['status', 'updated_at'])
    return _hand_dict(hand)


def lower_hand(*, user: User, room_id) -> None:
    room = _get_room(room_id)
    deleted, _details = VoiceHand.objects.filter(room=room, user=user).delete()
    if deleted and room.speak_mode == VoiceRoom.SpeakMode.RAISE_HAND and not _is_owner_or_teacher(room, user):
        _speaking_after_commit(room, [user.id], False)


def list_hands(*, user: User, room_id) -> list:
    room = _get_room(room_id)
    if not _is_owner_or_teacher(room, user):
        raise PermissionDenied(_("Qo'l ko'targanlar ro'yxatini faqat xona egasi ko'ra oladi."))
    return [_hand_dict(h) for h in room.hands.select_related('user')]


def answer_hand(*, user: User, room_id, target_user_id, allow: bool) -> list:
    """Xona egasi: `allow=True` - so'zga chiqishga ruxsat (holat `allowed`), `False` - qo'lni tushirish (ro'yxatdan olib tashlash)."""
    room = _get_room(room_id)
    if not _is_owner_or_teacher(room, user):
        raise PermissionDenied(_("Faqat xona egasi ruxsat bera oladi."))
    qs = VoiceHand.objects.filter(room=room, user_id=target_user_id)
    if not qs.exists():
        raise NotFound(_("Bu a'zo qo'l ko'tarmagan."))
    if allow:
        qs.update(status=VoiceHand.Status.ALLOWED)
    else:
        qs.delete()
    if room.speak_mode == VoiceRoom.SpeakMode.RAISE_HAND:
        _speaking_after_commit(room, [target_user_id], allow)
    return list_hands(user=user, room_id=room_id)


def _get_room(room_id) -> VoiceRoom:
    try:
        return VoiceRoom.objects.select_related('course').get(pk=room_id)
    except (VoiceRoom.DoesNotExist, ValueError, TypeError, DjangoValidationError):
        raise NotFound(_('Xona topilmadi.'))


@transaction.atomic
def create_room(
    *, user: User, course: Course, title: str = '',
    access_mode: str = VoiceRoom.AccessMode.OPEN, speak_mode: str = VoiceRoom.SpeakMode.OPEN, scheduled_at=None,
) -> VoiceRoom:
    if not _is_member(course, user):
        raise PermissionDenied(_("Siz bu guruh a'zosi emassiz."))
    is_scheduled = bool(scheduled_at and scheduled_at > timezone.now())
    status = VoiceRoom.Status.SCHEDULED if is_scheduled else VoiceRoom.Status.LIVE
    # `select_for_update` + DB constraint (`unique_active_voice_room_per_course`)
    # — ikkalasi ham: birinchisi tushunarli xato xabari uchun, ikkinchisi
    # poyga holati (race condition)dan haqiqiy himoya sifatida.
    active_exists = (
        VoiceRoom.objects.select_for_update()
        .filter(course=course, status__in=[VoiceRoom.Status.SCHEDULED, VoiceRoom.Status.LIVE])
        .exists()
    )
    if active_exists:
        raise ValidationError(_('Bu guruhda allaqachon faol ovozli xona bor.'))
    try:
        room = VoiceRoom.objects.create(
            course=course, created_by=user, title=title, access_mode=access_mode, speak_mode=speak_mode,
            status=status, scheduled_at=scheduled_at,
            started_at=None if is_scheduled else timezone.now(),
        )
    except IntegrityError:
        raise ValidationError(_('Bu guruhda allaqachon faol ovozli xona bor.'))
    audit.record(action='voice.create', actor=user, target=room)
    _announce_room(room, user)
    return room


def _token_payload(room: VoiceRoom, user: User) -> dict:
    is_moderator = _is_owner_or_teacher(room, user)
    can_speak = may_speak(room, user)
    token = (
        AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(f'user-{user.id}')
        .with_name(user.get_full_name() or user.username)
        .with_ttl(timedelta(hours=4))
        .with_grants(VideoGrants(
            room_join=True,
            room=room.room_name,
            room_admin=is_moderator,
            can_publish=can_speak,
            can_subscribe=True,
            # Ovozli suhbat — faqat mikrofon; kamera/ekran ulashish yo'q
            # (darslardagi video-xonadan farqli, bu shunchaki ovozli kanal).
            # MUHIM: bu yerda protobuf `TrackSource` enumi EMAS, satr kerak —
            # `VideoGrants` JWT claim (JSON) sifatida kodlanadi, LiveKit
            # serveri esa `canPublishSources`ni satr ro'yxati deb kutadi
            # (protobuf enum ishlatilsa, JSON'da RAQAM chiqib, server tokenni
            # "cannot unmarshal number into ... string" xatosi bilan rad
            # etadi — production'da aynan shu xato topilgan, 2026-09-22).
            # `apps.live.services`dagi protobuf enum ishlatilgan joylar
            # (masalan `ParticipantPermission`) BOSHQA — ular haqiqiy
            # gRPC/protobuf xabar, JWT emas, shuning uchun to'g'ri qoladi.
            can_publish_sources=['microphone'],
        ))
    )
    return {
        'token': token.to_jwt(), 'url': settings.LIVEKIT_URL, 'room': room.room_name,
        'is_moderator': is_moderator, 'speak_mode': room.speak_mode, 'can_speak': can_speak,
    }


@transaction.atomic
def join_room(*, user: User, room_id, request=None) -> dict:
    try:
        room = VoiceRoom.objects.select_for_update().select_related('course').get(pk=room_id)
    except (VoiceRoom.DoesNotExist, ValueError, TypeError, DjangoValidationError):
        raise NotFound(_('Xona topilmadi.'))
    if room.status == VoiceRoom.Status.ENDED:
        raise ValidationError(_('Bu xona yopilgan.'))
    if not _is_member(room.course, user):
        raise PermissionDenied(_("Siz bu guruh a'zosi emassiz."))

    is_moderator = _is_owner_or_teacher(room, user)
    if room.status == VoiceRoom.Status.SCHEDULED:
        if room.scheduled_at and timezone.now() < room.scheduled_at and not is_moderator:
            raise ValidationError(_('Xona hali boshlanmagan.'))
        room.status = VoiceRoom.Status.LIVE
        room.started_at = timezone.now()
        room.save(update_fields=['status', 'started_at'])
        _announce_room(room, user)

    if not _may_enter(room, user):
        raise PermissionDenied(_("Bu xonaga kirish uchun avval so'rov yuboring va tasdiqlanishini kuting."))

    if not VoiceRoomParticipant.objects.filter(room=room, user=user, left_at__isnull=True).exists():
        VoiceRoomParticipant.objects.create(room=room, user=user)

    audit.record(action='voice.join', actor=user, target=room, request=request)
    return _token_payload(room, user)


def _maybe_close_if_empty(room_id) -> None:
    still_inside = VoiceRoomParticipant.objects.filter(room_id=room_id, left_at__isnull=True).exists()
    if still_inside:
        return
    VoiceRoom.objects.filter(pk=room_id, status=VoiceRoom.Status.LIVE).update(
        status=VoiceRoom.Status.ENDED, ended_at=timezone.now(),
    )


@transaction.atomic
def leave_room(*, user: User, room_id, request=None) -> bool:
    updated = VoiceRoomParticipant.objects.filter(
        room_id=room_id, user=user, left_at__isnull=True,
    ).update(left_at=timezone.now())
    if updated:
        audit.record(action='voice.leave', actor=user, meta={'room_id': str(room_id)}, request=request)
        _maybe_close_if_empty(room_id)
    return bool(updated)


@transaction.atomic
def close_room(*, user: User, room_id, request=None) -> VoiceRoom:
    room = _get_room(room_id)
    if not _is_owner_or_teacher(room, user):
        raise PermissionDenied(_('Faqat xona egasi yoki kurs o\'qituvchisi yopa oladi.'))
    if room.status != VoiceRoom.Status.ENDED:
        room.status = VoiceRoom.Status.ENDED
        room.ended_at = timezone.now()
        room.save(update_fields=['status', 'ended_at'])
        VoiceRoomParticipant.objects.filter(room=room, left_at__isnull=True).update(left_at=timezone.now())
        audit.record(action='voice.close', actor=user, target=room, request=request)
        # Bazada yopilgani yetmaydi: xonadagilar LiveKit'da gaplashishda davom etardi
        name = room.room_name
        transaction.on_commit(lambda: background.run(_livekit, 'xonani yopish', 'delete_room', DeleteRoomRequest(room=name)))
    return room


@transaction.atomic
def request_join(*, user: User, room_id, request=None) -> VoiceRoomJoinRequest:
    room = _get_room(room_id)
    if room.access_mode != VoiceRoom.AccessMode.INVITE_ONLY:
        raise ValidationError(_("Bu xona ochiq — so'rov shart emas, to'g'ridan-to'g'ri kiring."))
    if room.status == VoiceRoom.Status.ENDED:
        raise ValidationError(_('Bu xona yopilgan.'))
    if not _is_member(room.course, user):
        raise PermissionDenied(_("Siz bu guruh a'zosi emassiz."))
    if _is_owner_or_teacher(room, user):
        raise ValidationError(_("Xona egasi/o'qituvchiga so'rov kerak emas."))

    join_request, created = VoiceRoomJoinRequest.objects.get_or_create(
        room=room, user=user, defaults={'status': VoiceRoomJoinRequest.Status.PENDING},
    )
    asked = created
    if not created and join_request.status == VoiceRoomJoinRequest.Status.DENIED:
        asked = True
        join_request.status = VoiceRoomJoinRequest.Status.PENDING
        join_request.save(update_fields=['status'])
    if asked:  # takroriy bosish egasiga ikkinchi xabar yubormaydi
        _notify(room=room, sender=user, user_ids=[room.created_by_id, room.course.teacher_id], kind='voice.join_requested',
                text=lambda: _("%(name)s «%(title)s» ovozli suhbatiga kirishni so'radi.") % {
                    'name': _name(user), 'title': room.title or room.course.title})
    audit.record(action='voice.request_join', actor=user, target=room, request=request)
    return join_request


def list_join_requests(*, user: User, room_id):
    """Faqat xona egasi yoki kurs o'qituvchisi so'rovlar ro'yxatini ko'radi
    (boshqa a'zolar kimning so'raganini bilmasligi kerak)."""
    room = _get_room(room_id)
    if not _is_owner_or_teacher(room, user):
        raise PermissionDenied(_('Faqat xona egasi yoki kurs o\'qituvchisi so\'rovlarni ko\'ra oladi.'))
    return room.join_requests.select_related('user').order_by('created_at')


@transaction.atomic
def invite(*, user: User, room_id, user_ids, request=None) -> list:
    """Xona egasi yoki o'qituvchi guruh a'zolarini xonaga taklif qiladi: ular so'rov yubormasdan kiradi va bildirishnoma oladi.
    Hammasi yoki hech biri: ro'yxatda guruhda yo'q odam bo'lsa hech kim taklif qilinmaydi. Qaytaradi: taklif qilinganlar id'lari."""
    room = _get_room(room_id)
    if not _is_owner_or_teacher(room, user):
        raise PermissionDenied(_("Xonaga faqat uning egasi yoki kurs o'qituvchisi taklif qiladi."))
    ids = clean_uuid_list(user_ids, 'user_ids')
    if room.status == VoiceRoom.Status.ENDED:
        raise ValidationError(_('Bu xona yopilgan.'))
    members = set(Enrollment.objects.filter(
        course=room.course, status=_ENROLLED, student_id__in=ids, student__is_active=True).values_list('student_id', flat=True))
    if members != set(ids):
        raise ValidationError({'user_ids': _("Faqat shu guruh a'zolarini taklif qilish mumkin.")})
    for member_id in ids:
        VoiceRoomJoinRequest.objects.update_or_create(
            room=room, user_id=member_id, defaults={'status': VoiceRoomJoinRequest.Status.APPROVED})
    inside = set(room.participants.filter(left_at__isnull=True).values_list('user_id', flat=True))
    names = {'name': _name(user), 'title': room.title or room.course.title}
    _notify(room=room, sender=user, user_ids=[i for i in ids if i not in inside], kind='voice.invited',
            text=lambda: _("%(name)s sizni «%(title)s» ovozli suhbatiga taklif qildi.") % names)
    audit.record(action='voice.invite', actor=user, target=room, meta={'user_ids': [str(i) for i in ids]}, request=request)
    return [str(i) for i in ids]


def invitable(*, user: User, room_id, q=None) -> list:
    """Taklif oynasi uchun: guruh a'zolari, so'rovi/taklifi holati va hozir ichkaridaligi. `q` — ism yoki login bo'yicha qidiruv."""
    room = _get_room(room_id)
    if not _is_owner_or_teacher(room, user):
        raise PermissionDenied(_("Xonaga faqat uning egasi yoki kurs o'qituvchisi taklif qiladi."))
    people = User.objects.filter(
        enrollments__course=room.course, enrollments__status=_ENROLLED, is_active=True).exclude(pk=user.pk).distinct()
    for word in search_term(q).split():
        people = people.filter(Q(first_name__icontains=word) | Q(last_name__icontains=word) | Q(username__icontains=word))
    statuses = dict(room.join_requests.values_list('user_id', 'status'))
    inside = set(room.participants.filter(left_at__isnull=True).values_list('user_id', flat=True))
    return [{
        'id': str(person.id), 'name': _name(person), 'username': person.username, 'avatar': person.avatar.url if person.avatar else None,
        'request_status': statuses.get(person.id), 'is_inside': person.id in inside,
    } for person in people.order_by('first_name', 'last_name', 'username')[:500]]


@transaction.atomic
def _respond_request(*, user: User, room_id, request_id, new_status: str, request=None) -> VoiceRoomJoinRequest:
    try:
        join_request = VoiceRoomJoinRequest.objects.select_for_update(of=('self',)).select_related('room', 'room__course').get(
            pk=request_id, room_id=room_id,
        )
    except (VoiceRoomJoinRequest.DoesNotExist, ValueError, TypeError, DjangoValidationError):
        raise NotFound(_("So'rov topilmadi."))
    if not _is_owner_or_teacher(join_request.room, user):
        raise PermissionDenied(_('Faqat xona egasi yoki kurs o\'qituvchisi javob bera oladi.'))
    room = join_request.room
    if room.status == VoiceRoom.Status.ENDED:
        raise ValidationError(_('Bu xona yopilgan.'))
    if join_request.status == new_status:  # takroriy bosish
        return join_request
    join_request.status = new_status
    join_request.save(update_fields=['status'])
    approved = new_status == VoiceRoomJoinRequest.Status.APPROVED
    names = {'title': room.title or room.course.title}
    _notify(room=room, sender=user, user_ids=[join_request.user_id], kind=f'voice.request_{new_status}',
            text=lambda: (_("«%(title)s» ovozli suhbatiga so'rovingiz qabul qilindi. Kirishingiz mumkin.") if approved
                      else _("«%(title)s» ovozli suhbatiga so'rovingiz rad etildi.")) % names)
    if not approved and room.participants.filter(user_id=join_request.user_id, left_at__isnull=True).exists():
        transaction.on_commit(lambda: background.run(_put_out, room, join_request.user_id))
    audit.record(action=f'voice.request_{new_status}', actor=user, target=join_request, request=request)
    return join_request


def approve_request(*, user: User, room_id, request_id, request=None) -> VoiceRoomJoinRequest:
    return _respond_request(
        user=user, room_id=room_id, request_id=request_id,
        new_status=VoiceRoomJoinRequest.Status.APPROVED, request=request,
    )


def deny_request(*, user: User, room_id, request_id, request=None) -> VoiceRoomJoinRequest:
    return _respond_request(
        user=user, room_id=room_id, request_id=request_id,
        new_status=VoiceRoomJoinRequest.Status.DENIED, request=request,
    )
