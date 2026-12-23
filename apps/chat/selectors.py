"""Chat selectors — o'qish yo'li: kim qaysi xonani ko'radi."""
from datetime import datetime, timezone as dt_timezone

from django.db.models import Count, DateTimeField, Exists, IntegerField, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce

from apps.accounts.models import User
from apps.lessons.models import Enrollment

from . import contacts
from .models import ChatRoom, Message, MessageReaction, RoomMember, RoomRead


_EPOCH = datetime(1970, 1, 1, tzinfo=dt_timezone.utc)


def with_room_stats(qs, user: User):
    """Xonalar ro'yxati uchun o'qilmaganlar soni, birinchi o'qilmagan xabar, belgilanish (@) va oxirgi o'qilgan xabar —
    bitta SO'ROVDA (avval har xona uchun 4-5 ta alohida so'rov ketardi). Mantiq `ChatRoomSerializer._unread_qs` bilan bir xil."""
    read_at = Subquery(RoomRead.objects.filter(room=OuterRef('pk'), user=user).values('last_read_at')[:1], output_field=DateTimeField())
    qs = qs.annotate(room_read_at=read_at)
    unread = (
        Message.objects.filter(room=OuterRef('pk'), deleted_at__isnull=True, thread_root__isnull=True)
        .exclude(sender=user).exclude(hides__user=user)
        .filter(created_at__gt=Coalesce(OuterRef('room_read_at'), Value(_EPOCH, output_field=DateTimeField())))
    )
    last_read = Message.objects.filter(
        room=OuterRef('pk'), deleted_at__isnull=True, thread_root__isnull=True, created_at__lte=OuterRef('room_read_at'),
    ).order_by('-created_at').values('id')[:1]
    return qs.annotate(
        room_unread=Coalesce(Subquery(unread.order_by().values('room').annotate(c=Count('pk')).values('c'), output_field=IntegerField()), 0),
        room_first_unread=Subquery(unread.order_by('created_at').values('id')[:1]),
        room_has_mention=Exists(unread.filter(mentions=user)),
        room_last_read_id=Subquery(last_read),
    )


def rooms_for(user: User):
    """Foydalanuvchi a'zo bo'lgan xonalar.

    - Kurs guruhi: o'qituvchi (kurs egasi) yoki tasdiqlangan o'quvchi.
    - Direct: taraflardan biri (pending/blocked ham ro'yxatda ko'rinadi —
      holatini ko'rsatish uchun; yozish esa faqat ACTIVE'da).
    - Kanal: egasi (o'qituvchi) yoki a'zo.
    """
    approved_courses = Enrollment.objects.filter(
        student=user, status=Enrollment.Status.APPROVED,
    ).values('course_id')
    return (
        ChatRoom.objects
        .filter(
            Q(kind=ChatRoom.Kind.COURSE, course__is_deleted=False)
            & (Q(course__teacher=user) | Q(course_id__in=approved_courses))
            | Q(kind=ChatRoom.Kind.DIRECT) & (Q(teacher=user) | Q(student=user))
            | Q(kind=ChatRoom.Kind.CHANNEL) & (Q(teacher=user) | Q(members__user=user))
        )
        .select_related('course', 'course__teacher', 'teacher', 'student')
        .distinct()
    )


EDITABLE_TYPES = (Message.Type.TEXT, Message.Type.FILE, Message.Type.IMAGE, Message.Type.VIDEO)


def can_read(user: User, room: ChatRoom) -> bool:
    if room.kind == ChatRoom.Kind.DIRECT:
        return user.id in (room.teacher_id, room.student_id)
    if room.kind == ChatRoom.Kind.CHANNEL:
        if room.teacher_id == user.id:
            return True
        memo = room.__dict__.setdefault('_can_read_memo', {})
        if user.id not in memo:
            memo[user.id] = RoomMember.objects.filter(room=room, user=user).exists()
        return memo[user.id]
    if room.course.is_deleted:
        return False  # o'chirilgan klub: xona bazada qoladi, lekin hech kimga ochilmaydi
    if room.course.teacher_id == user.id:
        return True
    # Ro'yxatda bitta xona uchun can_write/capabilities/can_pin shuni qayta-qayta so'raydi — natijani xona ob'ektida eslab qolamiz
    memo = room.__dict__.setdefault('_can_read_memo', {})
    if user.id not in memo:
        memo[user.id] = Enrollment.objects.filter(
            course=room.course, student=user, status=Enrollment.Status.APPROVED,
        ).exists()
    return memo[user.id]


def remember_membership(user: User, room: ChatRoom, is_member: bool) -> None:
    """Ro'yxat a'zolarni birdan olgan bo'lsa `can_read` har xonaga alohida so'ramaydi."""
    room.__dict__.setdefault('_can_read_memo', {})[user.id] = is_member


def can_write(user: User, room: ChatRoom) -> bool:
    if not can_read(user, room):
        return False
    if room.kind == ChatRoom.Kind.DIRECT:
        if room.direct_status != ChatRoom.DirectStatus.ACTIVE:
            return False
        if contacts.is_family(room):  # ota-ona va farzand: faqat bog'lanish tasdiqlangan paytda
            return (room.student_id if user.id == room.teacher_id else room.teacher_id) in contacts.family_ids(user)
        if user.id == room.teacher_id or user.role != User.Role.PARENT:
            return True
        # Kuzatuvchi: farzandining o'qituvchisiga yoki o'ziga yozgan o'qituvchiga. Bog'lanish bekor qilinsa yoki farzand guruhdan
        # chiqsa yopiladi — o'qituvchi yana o'zi yozmaguncha.
        return room.teacher_opened or room.teacher_id in contacts.children_teacher_ids(user)
    if room.kind == ChatRoom.Kind.CHANNEL:
        return room.teacher_id == user.id  # post yozish — faqat egasi (izohlar 2026-12-22 da olib tashlangan)
    return True  # kurs guruhi: har bir a'zo yozadi (e'lon rejimi 2026-12-19 da olib tashlangan)


def can_edit(user: User, room: ChatRoom, message: Message) -> bool:
    """O'z xabarini tahrirlash: yozish huquqi hozir ham bo'lsa (bloklangan odam eski xabarini o'zgartirib yozaverolmaydi)."""
    if message.sender_id != user.id or message.kind != Message.Kind.USER or message.message_type not in EDITABLE_TYPES:
        return False
    # ro'yxatda har bir xabar uchun so'raladi, shuning uchun natija xona ob'ektida eslab qolinadi
    memo = room.__dict__.setdefault('_can_edit_memo', {})
    if user.id not in memo:
        memo[user.id] = can_write(user, room)
    return memo[user.id]


def is_room_teacher(user: User, room: ChatRoom) -> bool:
    """Kurs guruhining (yoki kanalning) o'qituvchisi — guruhni boshqarish huquqi shunda."""
    if room.kind == ChatRoom.Kind.CHANNEL:
        return room.teacher_id == user.id
    return room.kind == ChatRoom.Kind.COURSE and room.course.teacher_id == user.id


def can_pin(user: User, room: ChatRoom) -> bool:
    """Qadash huquqi: kurs guruhida faqat o'qituvchi, direct chatda ikkala tomon."""
    if room.kind in (ChatRoom.Kind.COURSE, ChatRoom.Kind.CHANNEL):
        return is_room_teacher(user, room)
    return can_read(user, room)


def can_download(user: User, room: ChatRoom, message: Message | None = None) -> bool:
    """Faylni qurilmaga saqlash (va uzatish). Faylni yuborgan odam doim saqlay oladi. U yuklab olishni yopgan bo'lsa
    (`message.allow_download=False`) qolgan hammaga, o'qituvchiga ham, yopiq. Aks holda guruh sozlamasi hal qiladi: yoniq, yoki
    o'qituvchi, yoki shaxsiy chat."""
    if message is not None:
        if message.sender_id == user.id:
            return True
        if not message.allow_download:
            return False
    return room.allow_downloads or room.kind == ChatRoom.Kind.DIRECT or is_room_teacher(user, room)


def capabilities(user: User, room: ChatRoom, message: Message) -> dict:
    """Shu foydalanuvchi bu xabar bilan nima qila oladi (frontend tugmalarni shunga qarab yashiradi).
    `delete` — "men uchun o'chirish" (har doim mumkin), `delete_everyone` — hamma uchun (muallif yoki guruh o'qituvchisi)."""
    user_message = message.kind == Message.Kind.USER
    own = message.sender_id == user.id
    has_file, downloadable = bool(message.file), can_download(user, room, message)
    return {
        'edit': can_edit(user, room, message),
        'delete': True,
        'delete_everyone': own or is_room_teacher(user, room),
        'pin': can_pin(user, room),
        'react': True,
        'forward': user_message and message.message_type != Message.Type.ASSIGNMENT and (downloadable or not has_file),
        'download': has_file and downloadable,
    }


def visible_messages(room: ChatRoom, user: User):
    """Foydalanuvchi ko'radigan xabarlar: hamma uchun o'chirilganlar va "men uchun o'chirilgan"lar chiqarilgan.
    Eski kanal izohlari (`thread_root`, 2026-12-22 gacha yozilgan) bazada turadi, lekin hech qayerda ko'rinmaydi."""
    return (
        room.messages.filter(thread_root__isnull=True, deleted_at__isnull=True)
        .exclude(hides__user=user)
        .select_related('sender', 'reply_to', 'reply_to__sender', 'assignment', 'forwarded_from_author')
        .prefetch_related('mentions', 'files', Prefetch('reactions', queryset=MessageReaction.objects.only('message_id', 'user_id', 'emoji')))
    )


def hidden_filter(user: User):
    """Ro'yxatdan yashirilgan suhbatlar: foydalanuvchi "o'chirgan" va shundan keyin yangi xabar kelmagan."""
    newer = Message.objects.filter(
        room=OuterRef('room'), created_at__gt=OuterRef('hidden_at'), deleted_at__isnull=True,
    )
    return RoomRead.objects.filter(user=user, hidden_at__isnull=False).annotate(
        has_new=Exists(newer),
    ).filter(has_new=False)


def member_ids_map(rooms: list) -> dict:
    """`{xona_id: a'zolar}` — ro'yxat uchun: kurs guruhlari a'zolari bitta so'rov bilan (tarkib `member_ids` bilan bir xil)."""
    students: dict = {}
    course_ids = [room.course_id for room in rooms if room.kind == ChatRoom.Kind.COURSE and room.course_id]
    for course_id, student_id in Enrollment.objects.filter(
            course_id__in=course_ids, status=Enrollment.Status.APPROVED).values_list('course_id', 'student_id'):
        students.setdefault(course_id, []).append(student_id)
    return {
        room.pk: [room.course.teacher_id, *students.get(room.course_id, [])]
        if room.kind == ChatRoom.Kind.COURSE and room.course_id else member_ids(room)
        for room in rooms
    }


def member_ids(room: ChatRoom) -> list:
    """Xonaning barcha a'zolari (kurs guruhi: o'qituvchi + tasdiqlangan o'quvchilar; direct: ikki tomon)."""
    if room.kind == ChatRoom.Kind.DIRECT:
        return [i for i in (room.teacher_id, room.student_id) if i]
    if room.kind == ChatRoom.Kind.CHANNEL:
        return [room.teacher_id, *RoomMember.objects.filter(room=room).values_list('user_id', flat=True)]
    students = Enrollment.objects.filter(
        course_id=room.course_id, status=Enrollment.Status.APPROVED,
    ).values_list('student_id', flat=True)
    return [room.course.teacher_id, *students]
