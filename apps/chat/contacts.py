"""Kim kimga yoza oladi (shaxsiy chat) va "odamlar" qidiruvi — bitta joyda (2026-11-10).

Kelishilgan qoidalar:
  - O'qituvchi -> ISTALGAN o'quvchi, kuzatuvchi va (tasdiqlangan) o'qituvchi: so'rovsiz ("write", chat darhol ACTIVE) —
    2026-12-19 gacha faqat o'z o'quvchisi va uning ota-onasiga edi. Boshqa o'qituvchi bloklagan bo'lsa: "none".
  - O'quvchi -> ISTALGAN o'qituvchi: so'rov ("request"), o'qituvchi accept/block qiladi.
  - Ota-ona -> farzandining o'qituvchilari: so'rovsiz ("write", 2026-12-20); chat yopilgan yoki kutilayotgan bo'lsa "request".
    Unga o'zi yozgan o'qituvchiga javob: "write".
  - Ota-ona <-> tasdiqlangan farzandi: "write" ikkala tomonga (2026-12-20). Bog'lanish uzilsa yopiladi.
  - Qolgan hamma juftliklar (o'quvchi<->o'quvchi, begona o'quvchi<->ota-ona, ...): "none".
  - Spam deb belgilangan chat ("spam" holati): har ikki tomon uchun "none" — faqat admin qayta ochadi.

DIRECT xonada `teacher` — o'qituvchi, `student` — O'QITUVCHIDAN BOSHQA ishtirokchi (o'quvchi YOKI ota-ona):
Ota-ona va farzand suhbatida `teacher` — ota-ona, `student` — farzand (`is_family`).
Ikki o'qituvchi suhbatida `teacher` — chatni ochgani, `student` — ikkinchisi; xona doim `room_between` bilan qidiriladi.
juftlik unique va mavjud kod (`rooms_for`, `member_ids`, `title_for`) o'zgarishsiz ishlaydi.
"""
from django.db.models import Q

from apps.accounts.models import ParentChildLink, User
from apps.lessons.models import Enrollment

from .models import ChatRoom

WRITE, REQUEST, NONE = 'write', 'request', 'none'


def own_student_ids(teacher: User) -> set:
    return set(
        Enrollment.objects.filter(course__teacher=teacher, status=Enrollment.Status.APPROVED)
        .values_list('student_id', flat=True)
    )


def family_ids(user: User) -> set:
    """Ota-ona uchun tasdiqlangan farzandlari, o'quvchi uchun uni kuzatayotgan ota-onalari."""
    links = ParentChildLink.objects.filter(status=ParentChildLink.Status.APPROVED)
    if user.role == User.Role.PARENT:
        return set(links.filter(parent=user).values_list('student_id', flat=True))
    return set(links.filter(student=user).values_list('parent_id', flat=True))


def is_family(room: ChatRoom) -> bool:
    return room.kind == ChatRoom.Kind.DIRECT and room.teacher is not None and room.teacher.role == User.Role.PARENT


def children_teacher_ids(parent: User, child_id=None) -> set:
    """Ota-onaning tasdiqlangan farzandlari (yoki faqat `child_id`) o'qiydigan guruhlarning o'qituvchilari."""
    children = ParentChildLink.objects.filter(
        parent=parent, status=ParentChildLink.Status.APPROVED,
    ).values('student_id')
    if child_id is not None:
        children = children.filter(student_id=child_id)
    return set(
        Enrollment.objects.filter(student_id__in=children, status=Enrollment.Status.APPROVED)
        .values_list('course__teacher_id', flat=True)
    )


def children_by_parent(teacher: User) -> dict:
    """{ota-ona_id: [{id, name}]} — har ota-onaning SHU o'qituvchi guruhlarida o'qiydigan tasdiqlangan farzandlari. Suhbatda
    "kimning ota-onasi" ko'rinib turishi uchun; boshqa o'qituvchida o'qiydigan farzandlari oshkor qilinmaydi. Bitta so'rov."""
    links = ParentChildLink.objects.filter(
        status=ParentChildLink.Status.APPROVED,
        student_id__in=Enrollment.objects.filter(
            course__teacher=teacher, course__is_deleted=False, status=Enrollment.Status.APPROVED,
        ).values('student_id'),
    ).select_related('student').order_by('student__first_name', 'student__username')
    result = {}
    for link in links:
        result.setdefault(link.parent_id, []).append(
            {'id': str(link.student_id), 'name': link.student.get_full_name() or link.student.username})
    return result


def room_between(one_id, other_id) -> ChatRoom | None:
    """Ikki odamning shaxsiy xonasi — kim qaysi tomonda turganidan qat'i nazar."""
    return ChatRoom.objects.filter(
        Q(teacher_id=one_id, student_id=other_id) | Q(teacher_id=other_id, student_id=one_id), kind=ChatRoom.Kind.DIRECT,
    ).order_by('created_at').first()


def blocked_by_other(user: User, room: ChatRoom | None) -> bool:
    """Suhbatdosh o'qituvchi bloklagan — `user` uni o'zi qayta ocha olmaydi."""
    return (room is not None and room.direct_status == ChatRoom.DirectStatus.BLOCKED
            and (room.blocked_by_id or room.teacher_id) != user.pk)


def can_message(viewer: User, other: User, room: ChatRoom | None = None) -> str:
    """`write` | `request` | `none` — yakka juftlik uchun."""
    return _policy(viewer, other, room or room_between(viewer.pk, other.pk), _context(viewer))


def _context(viewer: User) -> dict:
    if viewer.role == User.Role.PARENT:
        return {'teachers': children_teacher_ids(viewer), 'family': family_ids(viewer)}
    return {'family': family_ids(viewer)} if viewer.role == User.Role.STUDENT else {}


def _policy(viewer: User, other: User, room: ChatRoom | None, ctx: dict) -> str:
    if viewer.pk == other.pk or not other.is_active:
        return NONE
    if room is not None and room.direct_status == ChatRoom.DirectStatus.SPAM:
        return NONE
    if viewer.role == User.Role.TEACHER:
        known = other.role in (User.Role.STUDENT, User.Role.PARENT) or (other.role == User.Role.TEACHER and other.is_approved)
        return WRITE if known and not blocked_by_other(viewer, room) else NONE
    if {viewer.role, other.role} == {User.Role.PARENT, User.Role.STUDENT}:
        return WRITE if other.pk in ctx['family'] else NONE
    if other.role != User.Role.TEACHER:
        return NONE
    if viewer.role == User.Role.PARENT and other.pk not in ctx['teachers']:
        answering = room is not None and room.teacher_opened and room.direct_status == ChatRoom.DirectStatus.ACTIVE
        return WRITE if answering else NONE
    if viewer.role not in (User.Role.STUDENT, User.Role.PARENT):
        return NONE
    if room is not None and room.direct_status == ChatRoom.DirectStatus.ACTIVE:
        return WRITE
    return WRITE if room is None and viewer.role == User.Role.PARENT and other.is_approved else REQUEST


def _rooms_for_people(viewer: User, people: list) -> dict:
    """{boshqa_odam_id: xona} — bitta so'rovda (xonada `viewer` qaysi tomonda bo'lishidan qat'i nazar)."""
    ids = [p.pk for p in people]
    if not ids:
        return {}
    rooms = ChatRoom.objects.filter(
        Q(teacher=viewer, student_id__in=ids) | Q(student=viewer, teacher_id__in=ids), kind=ChatRoom.Kind.DIRECT,
    )
    return {(r.student_id if r.teacher_id == viewer.pk else r.teacher_id): r for r in rooms}


def people_row(person: User, room: ChatRoom | None, can: str) -> dict:
    """Begona odam uchun faqat ism, username, avatar, rol (telefon va boshqa ma'lumot CHIQMAYDI)."""
    return {
        'id': str(person.id), 'name': person.get_full_name() or person.username, 'username': person.username,
        'role': person.role, 'avatar': person.avatar.url if person.avatar else None,
        'room_id': str(room.id) if room and room.direct_status != ChatRoom.DirectStatus.BLOCKED else None,
        'direct_status': room.direct_status if room else None,
        'can_message': can,
    }


PEOPLE_LIMIT = 20


def _username_matches(viewer: User, term: str, role: str | None = None):
    """`@username`: butun platformadan, avval aniq mos, keyin boshlanishi, keyin ichida bo'lganlar."""
    from django.db.models import Case, IntegerField, Value, When

    qs = (
        User.objects.filter(is_active=True, username__icontains=term,
                            role__in=(User.Role.TEACHER, User.Role.STUDENT, User.Role.PARENT))
        .exclude(pk=viewer.pk).exclude(role=User.Role.TEACHER, is_approved=False)
        .annotate(rank=Case(
            When(username__iexact=term, then=Value(0)), When(username__istartswith=term, then=Value(1)),
            default=Value(2), output_field=IntegerField(),
        ))
    )
    if role:
        qs = qs.filter(role=role)
    return list(qs.order_by('rank', 'username')[:PEOPLE_LIMIT])


def _partner_name_matches(viewer: User, term: str, role: str | None = None):
    """Ism (`first_name`/`last_name`, "Ali Valiyev" ham): faqat so'rovchi bilan 1:1 xonasi (ochiq yoki kutilayotgan) bor odamlar."""
    rooms = ChatRoom.objects.filter(
        Q(teacher=viewer) | Q(student=viewer), kind=ChatRoom.Kind.DIRECT,
        direct_status__in=(ChatRoom.DirectStatus.ACTIVE, ChatRoom.DirectStatus.PENDING),
    ).values_list('teacher_id', 'student_id')
    partner_ids = {other for pair in rooms for other in pair if other and other != viewer.pk}
    if not partner_ids:
        return []
    qs = User.objects.filter(pk__in=partner_ids, is_active=True)
    if role:
        qs = qs.filter(role=role)
    for word in term.split():
        qs = qs.filter(Q(first_name__icontains=word) | Q(last_name__icontains=word))
    return list(qs.order_by('first_name', 'last_name', 'username')[:PEOPLE_LIMIT])


def merge_people(username_hits: list, name_hits: list, term: str, limit: int = PEOPLE_LIMIT) -> list:
    """Username aniq mos kelganlar birinchi, keyin ism bo'yicha topilgan suhbatdoshlar, keyin qolgan username mosliklari."""
    exact = [p for p in username_hits if p.username.lower() == term.lower()]
    merged = list({p.pk: p for p in exact + name_hits + username_hits}.values())
    return merged[:limit]


def people_search(viewer: User, q: str, role: str | None = None) -> list:
    """Odamlar qidiruvi (hamma rollar uchun bir xil qoida, 2026-12-05):

    - USERNAME bo'yicha — butun platformadan (faol, tasdiqlangan o'qituvchilar; o'zini chiqarmaydi).
    - ISM bo'yicha — faqat so'rovchi bilan 1:1 suhbati (ochiq yoki kutilayotgan) bor odamlar orasidan.
    Boshidagi `@` ixtiyoriy: `@krv006` va `krv006` bir xil natija beradi.
    Kim kimga yoza olishi (`can_message`) bu qoidadan mustaqil: masalan o'quvchi boshqa o'quvchini topadi, lekin `none`.
    `role` (teacher | student | parent) berilsa — faqat shu roldagilar (masalan o'quvchi o'qituvchi qidiradi).
    Har natijada `role`, `room_id`, `direct_status`, `can_message`.
    """
    from apps.core.text import search_term

    term = search_term(q)
    ordered = merge_people(_username_matches(viewer, term, role), _partner_name_matches(viewer, term, role), term) if term else []
    rooms = _rooms_for_people(viewer, ordered)
    ctx = _context(viewer)
    return [people_row(p, rooms.get(p.pk), _policy(viewer, p, rooms.get(p.pk), ctx)) for p in ordered]
