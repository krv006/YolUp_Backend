"""Kim kimga yoza oladi (shaxsiy chat) va "odamlar" qidiruvi — bitta joyda (2026-11-10).

Kelishilgan qoidalar:
  - O'qituvchi -> O'Z o'quvchisi / o'z o'quvchisining tasdiqlangan ota-onasi: so'rovsiz ("write", chat darhol ACTIVE).
    "O'z o'quvchisi" — guruhiga qo'shilgan har qanday o'quvchi, tasdiq kutayotgani (link orqali, PENDING) ham (2026-12-05).
  - O'quvchi -> ISTALGAN o'qituvchi: so'rov ("request"), o'qituvchi accept/block qiladi.
  - Ota-ona -> farzandining o'qituvchilari: so'rov ("request").
  - Qolgan hamma juftliklar (o'quvchi<->o'quvchi, o'quvchi<->ota-ona, ...): "none".
  - Spam deb belgilangan chat ("spam" holati): har ikki tomon uchun "none" — faqat admin qayta ochadi.

DIRECT xonada `teacher` — o'qituvchi, `student` — O'QITUVCHIDAN BOSHQA ishtirokchi (o'quvchi YOKI ota-ona):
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


def writable_student_ids(teacher: User) -> set:
    """O'qituvchi so'rovsiz yoza oladigan o'quvchilar: guruhiga qo'shilgan (APPROVED) yoki qo'shilish uchun so'rov
    yuborgan (PENDING — masalan tasdiq talab qiladigan taklif havolasi orqali). Rad etilgan (DECLINED) kirmaydi."""
    from django.db.models import Q

    # o'qituvchining o'z TAKLIFI (`invited_by`) kirmaydi: o'quvchi qabul qilguncha unga so'rovsiz yozib bo'lmaydi (2026-12-06 audit)
    return set(
        Enrollment.objects.filter(course__teacher=teacher).filter(
            Q(status=Enrollment.Status.APPROVED) | Q(status=Enrollment.Status.PENDING, invited_by__isnull=True),
        ).values_list('student_id', flat=True)
    )


def own_parent_ids(teacher: User) -> set:
    return set(
        ParentChildLink.objects.filter(
            status=ParentChildLink.Status.APPROVED, student_id__in=own_student_ids(teacher),
        ).values_list('parent_id', flat=True)
    )


def children_teacher_ids(parent: User) -> set:
    """Ota-onaning tasdiqlangan farzandlari o'qiydigan guruhlarning o'qituvchilari."""
    children = ParentChildLink.objects.filter(
        parent=parent, status=ParentChildLink.Status.APPROVED,
    ).values('student_id')
    return set(
        Enrollment.objects.filter(student_id__in=children, status=Enrollment.Status.APPROVED)
        .values_list('course__teacher_id', flat=True)
    )


def _room_between(teacher_id, participant_id):
    return ChatRoom.objects.filter(kind=ChatRoom.Kind.DIRECT, teacher_id=teacher_id, student_id=participant_id).first()


def can_message(viewer: User, other: User, room: ChatRoom | None = None) -> str:
    """`write` | `request` | `none` — yakka juftlik uchun."""
    return _policy(viewer, other, room, _context(viewer))


def _context(viewer: User) -> dict:
    if viewer.role == User.Role.TEACHER:
        return {'students': writable_student_ids(viewer), 'parents': own_parent_ids(viewer)}
    if viewer.role == User.Role.PARENT:
        return {'teachers': children_teacher_ids(viewer)}
    return {}


def _policy(viewer: User, other: User, room: ChatRoom | None, ctx: dict) -> str:
    if viewer.pk == other.pk or not other.is_active:
        return NONE
    if room is not None and room.direct_status == ChatRoom.DirectStatus.SPAM:
        return NONE
    if viewer.role == User.Role.TEACHER:
        if other.role == User.Role.STUDENT and other.pk in ctx['students']:
            return WRITE
        if other.role == User.Role.PARENT and other.pk in ctx['parents']:
            return WRITE
        return NONE
    if other.role != User.Role.TEACHER:
        return NONE
    if viewer.role == User.Role.PARENT and other.pk not in ctx['teachers']:
        return NONE
    if viewer.role not in (User.Role.STUDENT, User.Role.PARENT):
        return NONE
    if room is not None and room.direct_status == ChatRoom.DirectStatus.ACTIVE:
        return WRITE
    return REQUEST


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


def _username_matches(viewer: User, term: str):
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
    return list(qs.order_by('rank', 'username')[:PEOPLE_LIMIT])


def _partner_name_matches(viewer: User, term: str):
    """Ism (`first_name`/`last_name`, "Ali Valiyev" ham): faqat so'rovchi bilan 1:1 xonasi (ochiq yoki kutilayotgan) bor odamlar."""
    rooms = ChatRoom.objects.filter(
        Q(teacher=viewer) | Q(student=viewer), kind=ChatRoom.Kind.DIRECT,
        direct_status__in=(ChatRoom.DirectStatus.ACTIVE, ChatRoom.DirectStatus.PENDING),
    ).values_list('teacher_id', 'student_id')
    partner_ids = {other for pair in rooms for other in pair if other and other != viewer.pk}
    if not partner_ids:
        return []
    qs = User.objects.filter(pk__in=partner_ids, is_active=True)
    for word in term.split():
        qs = qs.filter(Q(first_name__icontains=word) | Q(last_name__icontains=word))
    return list(qs.order_by('first_name', 'last_name', 'username')[:PEOPLE_LIMIT])


def merge_people(username_hits: list, name_hits: list, term: str, limit: int = PEOPLE_LIMIT) -> list:
    """Username aniq mos kelganlar birinchi, keyin ism bo'yicha topilgan suhbatdoshlar, keyin qolgan username mosliklari."""
    exact = [p for p in username_hits if p.username.lower() == term.lower()]
    merged = list({p.pk: p for p in exact + name_hits + username_hits}.values())
    return merged[:limit]


def people_search(viewer: User, q: str) -> list:
    """Odamlar qidiruvi (hamma rollar uchun bir xil qoida, 2026-12-05):

    - USERNAME bo'yicha — butun platformadan (faol, tasdiqlangan o'qituvchilar; o'zini chiqarmaydi).
    - ISM bo'yicha — faqat so'rovchi bilan 1:1 suhbati (ochiq yoki kutilayotgan) bor odamlar orasidan.
    Boshidagi `@` ixtiyoriy: `@krv006` va `krv006` bir xil natija beradi.
    Kim kimga yoza olishi (`can_message`) bu qoidadan mustaqil: masalan o'quvchi boshqa o'quvchini topadi, lekin `none`.
    Har natijada `role`, `room_id`, `direct_status`, `can_message`.
    """
    from apps.core.text import search_term

    term = search_term(q)
    ordered = merge_people(_username_matches(viewer, term), _partner_name_matches(viewer, term), term) if term else []
    rooms = _rooms_for_people(viewer, ordered)
    ctx = _context(viewer)
    return [people_row(p, rooms.get(p.pk), _policy(viewer, p, rooms.get(p.pk), ctx)) for p in ordered]
