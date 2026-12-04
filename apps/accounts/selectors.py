"""Accounts selector layer — barcha o'quvchi (read-only) querylar shu yerda.

Qoida: ko'rish huquqi (kim nimani ko'radi) shu qatlamda kodlanadi, view'da emas.
"""
from django.db.models import Q, QuerySet

from .models import Consent, ParentChildLink, User


def links_for_user(user: User) -> QuerySet[ParentChildLink]:
    from django.db.models import Count

    return ParentChildLink.objects.filter(
        Q(parent=user) | Q(student=user)
    ).select_related('parent', 'student').annotate(
        _courses_count=Count('student__enrollments', filter=Q(student__enrollments__status='approved'), distinct=True),
    ).order_by('-created_at')


def approved_children(parent: User) -> QuerySet[User]:
    return User.objects.filter(
        parent_links__parent=parent,
        parent_links__status=ParentChildLink.Status.APPROVED,
    )


def is_linked(parent: User, student) -> bool:
    return ParentChildLink.objects.filter(
        parent=parent, student=student, status=ParentChildLink.Status.APPROVED
    ).exists()


def consents_for_parent(parent: User) -> QuerySet[Consent]:
    return Consent.objects.filter(
        student__parent_links__parent=parent,
        student__parent_links__status=ParentChildLink.Status.APPROVED,
    ).select_related('student')


def teacher_rating_stats(teacher: User) -> dict:
    """O'qituvchining BARCHA darslari bo'yicha o'rtacha ball va baholar soni.

    apps.lessons ichidan lazy import — apps.accounts'ni apps.lessons'ga
    bog'lab qo'ymaslik uchun (LessonRating faqat shu funksiya ichida kerak).
    """
    from django.db.models import Avg, Count

    from apps.lessons.models import LessonRating

    agg = LessonRating.objects.filter(lesson__course__teacher=teacher).aggregate(
        avg_rating=Avg('stars'), rating_count=Count('id'),
    )
    avg = agg['avg_rating']
    return {
        'avg_rating': round(avg, 2) if avg is not None else None,
        'rating_count': agg['rating_count'],
    }


def teacher_detail_stats(teacher: User) -> dict:
    """Bitta o'qituvchi uchun to'liq statistika (admin panel) — reyting
    (`teacher_rating_stats`) ustiga kurslar/darslar/o'quvchilar soni va
    baholar taqsimoti (1-5 yulduz bo'yicha necha marta qo'yilgani) qo'shiladi.
    """
    from django.db.models import Count

    from apps.lessons.models import Course, Enrollment, Lesson, LessonRating

    course_ids = list(Course.objects.filter(teacher=teacher, is_active=True).values_list('id', flat=True))
    student_count = User.objects.filter(
        role=User.Role.STUDENT,
        enrollments__course_id__in=course_ids,
        enrollments__status=Enrollment.Status.APPROVED,
    ).distinct().count()

    lessons = Lesson.objects.filter(course_id__in=course_ids)
    finished = lessons.filter(status=Lesson.Status.FINISHED).count()
    cancelled = lessons.filter(status=Lesson.Status.CANCELLED).count()
    scheduled = lessons.filter(status=Lesson.Status.SCHEDULED).count()
    reliability = round(finished / (finished + cancelled) * 100, 1) if (finished + cancelled) else None

    breakdown = {str(i): 0 for i in range(1, 6)}
    for row in (
        LessonRating.objects.filter(lesson__course__teacher=teacher, lesson__is_deleted=False)
        .values('stars').annotate(count=Count('id'))
    ):
        breakdown[str(row['stars'])] = row['count']

    return {
        **teacher_rating_stats(teacher),
        'rating_breakdown': breakdown,
        'course_count': len(course_ids),
        'student_count': student_count,
        'lessons_finished': finished,
        'lessons_cancelled': cancelled,
        'lessons_scheduled': scheduled,
        'reliability': reliability,
    }


def teacher_people_search(teacher, q: str) -> list:
    """Suhbatlar qidiruvidagi "Odamlar": o'qituvchining o'z guruhlaridagi o'quvchilar (tasdiq kutayotganlar ham) va
    ularning tasdiqlangan ota-onalari — ism, @username yoki telefon bo'yicha. `room_id` — shu odam bilan allaqachon
    ochiq 1:1 suhbat bo'lsa, aks holda `null`. Boshqa foydalanuvchilar ko'rinmaydi."""
    from django.db.models import Q

    from apps.chat.models import ChatRoom
    from apps.core.text import search_term
    from apps.lessons.models import Enrollment

    q = search_term(q)
    if not q:
        return []
    students = User.objects.filter(
        role=User.Role.STUDENT, enrollments__course__teacher=teacher,
        enrollments__status__in=(Enrollment.Status.APPROVED, Enrollment.Status.PENDING),
    )
    parents = User.objects.filter(
        role=User.Role.PARENT, child_links__status=ParentChildLink.Status.APPROVED,
        child_links__student__enrollments__course__teacher=teacher,
        child_links__student__enrollments__status=Enrollment.Status.APPROVED,
    )
    match = (
        Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(phone__icontains=q)
    )
    ids = list(dict.fromkeys(
        list(students.filter(match).values_list('id', flat=True)[:20])
        + list(parents.filter(match).values_list('id', flat=True)[:20])
    ))
    people = list(User.objects.filter(pk__in=ids).order_by('first_name', 'username')[:20])
    rooms = {
        room.student_id: str(room.id) for room in ChatRoom.objects.filter(
            kind=ChatRoom.Kind.DIRECT, teacher=teacher, student_id__in=[p.id for p in people],
        ).exclude(direct_status=ChatRoom.DirectStatus.BLOCKED)
    }
    return [{
        'id': str(person.id), 'name': person.get_full_name() or person.username, 'username': person.username,
        'role': person.role, 'avatar': person.avatar.url if person.avatar else None,
        'room_id': rooms.get(person.id),
    } for person in people]


def teacher_list() -> QuerySet[User]:
    """Admin uchun: barcha o'qituvchilar (reyting statistikasi bilan, UserSerializer orqali)."""
    return User.objects.filter(role=User.Role.TEACHER).order_by('first_name', 'last_name')


def pending_teachers() -> QuerySet[User]:
    """Admin tasdig'ini kutayotgan (hali tasdiqlanmagan) o'qituvchilar."""
    return User.objects.filter(role=User.Role.TEACHER, is_approved=False).order_by('-created_at')


def linked_accounts(user: User) -> QuerySet[User]:
    """Shu insonning ANIQ bog'langan BOSHQA rol-akkauntlari (`User.link_group`) — o'qituvchi + kuzatuvchi +
    o'quvchi kabi. Telefon raqami bo'yicha emas (2026-11-13): raqam tasdiqlanmaydi, shuning uchun begona
    kishi o'zgalar raqami bilan ro'yxatdan o'tib, akkauntni egallab olmasin. Bog'lanish `switch-role` bilan
    yangi akkaunt ochilganda yoki `services.link_account_with_password` orqali (boshqa akkaunt paroli bilan) paydo bo'ladi."""
    if not user.link_group:
        return User.objects.none()
    return User.objects.filter(link_group=user.link_group, is_active=True).exclude(pk=user.pk).order_by('role', 'username')


def has_switch_contact(user: User) -> bool:
    """Rol almashtirish uchun akkauntda telefon YOKI tasdiqlangan email bo'lishi kerak (begona akkauntni egallashdan
    himoya shu kontakt bo'yicha tekshiriladi)."""
    return bool(user.phone or ((user.email or '').strip() and (user.email_verified or user.email_exempt)))


def users_with_phone(raw_phone: str) -> QuerySet[User]:
    """Shu raqamli BARCHA akkauntlar — raqamlarni (faqat raqamlar) solishtirib: `901234567`,
    `+998 90 123 45 67` va `+998901234567` bir xil raqam hisoblanadi (2026-11-10: avval aniq satr
    solishtirilgani uchun bitta odamning akkauntlari bog'lanmay qolgan edi)."""
    from apps.core.sms import normalize_phone, phone_variants

    digits = normalize_phone(raw_phone)
    if not digits:
        return User.objects.none()
    ids = [
        u.pk for u in User.objects.filter(phone__in=phone_variants(raw_phone)).only('pk', 'phone')
        if normalize_phone(u.phone) == digits
    ]
    return User.objects.filter(pk__in=ids)
