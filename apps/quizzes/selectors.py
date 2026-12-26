"""Quizzes selector qatlami — "kim nimani ko'radi" qoidalari bitta joyda
(apps.lessons.selectors.lessons_for bilan bir xil naqsh)."""
from collections import Counter

from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone

from apps.accounts.models import ParentChildLink, User
from apps.lessons.models import Enrollment

from .models import Quiz, QuizAttempt

_ENROLLED = Enrollment.Status.APPROVED
_APPROVED = ParentChildLink.Status.APPROVED


def _in_unfinished_exam():
    """Test hali tugamagan imtihonga biriktirilganmi. Bunday test o'quvchi va ota-onaga ko'rinmaydi: savollarni imtihondan
    oldin (yoki imtihon payti alohida oynada) ko'rib bo'lmasin. Imtihonning o'zi savollarni `exams` orqali beradi."""
    from apps.exams.models import ExamSection

    return Exists(ExamSection.objects.filter(quiz=OuterRef('pk'), exam__ends_at__gt=timezone.now()))


def quizzes_for(user: User) -> QuerySet[Quiz]:
    qs = Quiz.objects.select_related('course', 'lesson')
    if user.role == User.Role.TEACHER:
        # Guruhdagi testlar + o'zi yozgan guruhsiz (fan bo'yicha) testlar.
        return qs.filter(Q(course__teacher=user) | Q(author=user)).exclude(course__is_deleted=True)
    # O'quvchi/ota-ona hali "ochilish kuni" kelmagan testni ko'rmaydi —
    # o'qituvchi esa tayyorlash uchun har doim ko'radi (yuqorida qaytdi).
    # Qoralama (`draft`) ham faqat o'qituvchiga ko'rinadi.
    not_yet_opened = Q(opens_at__isnull=False, opens_at__gt=timezone.now()) | Q(status=Quiz.Status.DRAFT)
    # Test guruhning faqat ba'zi o'quvchilariga berilgan bo'lsa (`assigned_students` bo'sh emas) — boshqalarga ko'rinmaydi
    through = Quiz.assigned_students.through
    restricted = Exists(through.objects.filter(quiz=OuterRef('pk')))
    if user.role == User.Role.STUDENT:
        mine = Exists(through.objects.filter(quiz=OuterRef('pk'), user=user))
        return qs.filter(
            course__enrollments__student=user, course__enrollments__status=_ENROLLED,
        ).filter(~restricted | mine).exclude(not_yet_opened).filter(~_in_unfinished_exam())
    if user.role == User.Role.PARENT:
        child_assigned = Exists(through.objects.filter(
            quiz=OuterRef('pk'), user__parent_links__parent=user, user__parent_links__status=_APPROVED,
        ))
        return qs.filter(
            course__enrollments__status=_ENROLLED,
            course__enrollments__student__parent_links__parent=user,
            course__enrollments__student__parent_links__status=_APPROVED,
        ).filter(~restricted | child_assigned).exclude(not_yet_opened).filter(~_in_unfinished_exam()).distinct()
    return qs


def names_in_course(course_ids) -> dict:
    """{test_id: ko'rinadigan nom} — nomsiz testda mavzu; bitta guruhda nom takrorlansa keyingilariga tartib raqami qo'shiladi
    (`Algebra`, `Algebra (2)`). Raqam yaratilgan tartibda beriladi, shuning uchun hamma ro'yxatda bir xil chiqadi."""
    names, seen = {}, Counter()
    rows = Quiz.objects.filter(course_id__in=course_ids).order_by('created_at', 'pk').values_list('pk', 'course_id', 'title', 'topic')
    for pk, course_id, title, topic in rows:
        name = title.strip() or topic.strip()
        seen[course_id, name.casefold()] += 1
        number = seen[course_id, name.casefold()]
        names[pk] = name if number == 1 else f'{name} ({number})'
    return names


def attempts_for(user: User, quiz: Quiz) -> QuerySet[QuizAttempt]:
    qs = QuizAttempt.objects.filter(quiz=quiz).select_related('student')
    if user.role == User.Role.STUDENT:
        return qs.filter(student=user)
    if user.role == User.Role.PARENT:
        return qs.filter(
            student__parent_links__parent=user,
            student__parent_links__status=_APPROVED,
        )
    # TEACHER (kursi tekshirilgan — views.py) / ADMIN / SUPER_ADMIN — hammasi.
    return qs
