"""Kurs davomat hisoboti: har o'quvchi uchun davomat va fokus foizi (frontend barcha yozuvlarni olib o'zi hisoblamasin).

Ta'riflar (tugagan darslar bo'yicha, tanlangan davrda):
  - davomat % = o'quvchi qatnashgan (`Attendance.joined_at` bor) darslar / davrdagi tugagan darslar soni.
  - fokus % = qatnashgan vaqtning dars oynasidan chiqib ketmagan ulushi. Chiqish (`exit`) dan qaytishgacha (`return`),
    qaytmagan bo'lsa chiqish/dars oxirigacha bo'lgan vaqt "chetda" hisoblanadi. Hamma qatnashgan darslar vaqti
    bo'yicha tortilgan o'rtacha. Qatnashmagan bo'lsa — `null`.
"""
from datetime import timedelta

from django.utils import timezone

from apps.accounts import consent
from apps.accounts.models import ParentChildLink, User

from .models import Attendance, Enrollment, FocusEvent, Lesson

RANGES = ('all', '30d', 'month')


def _name(user: User) -> str:
    return user.get_full_name() or user.username


def _lesson_end(lesson: Lesson):
    return lesson.began_at + timedelta(minutes=lesson.duration_min)


def _percent(part: float, whole: float):
    return round(part * 100 / whole) if whole > 0 else None


def _students_for(course, viewer: User) -> list:
    students = User.objects.filter(
        enrollments__course=course, enrollments__status=Enrollment.Status.APPROVED,
    ).distinct()
    if viewer.role == User.Role.STUDENT:
        students = students.filter(pk=viewer.pk)
    elif viewer.role == User.Role.PARENT:
        students = students.filter(
            parent_links__parent=viewer, parent_links__status=ParentChildLink.Status.APPROVED,
        ).exclude(pk__in=consent.denied_student_ids(  # `analytics` roziligi o'chiq farzand ota-ona hisobotida ko'rinmaydi
            ParentChildLink.objects.filter(parent=viewer, status=ParentChildLink.Status.APPROVED).values_list('student_id', flat=True),
            'analytics',
        ))
    return sorted(students, key=lambda u: _name(u).lower())


def _away_seconds(events: list, start, end) -> float:
    away, exited = 0.0, None
    for event in events:
        if event.kind == FocusEvent.Kind.EXIT and exited is None:
            exited = event.created_at
        elif event.kind == FocusEvent.Kind.RETURN and exited is not None:
            away += max(0.0, (min(event.created_at, end) - max(exited, start)).total_seconds())
            exited = None
    if exited is not None:
        away += max(0.0, (end - max(exited, start)).total_seconds())
    return away


def course_summary(*, course, viewer: User, range_key: str = 'all', now=None) -> dict:
    now = now or timezone.now()
    lessons = Lesson.objects.filter(course=course, is_deleted=False, status=Lesson.Status.FINISHED)
    if range_key == '30d':
        lessons = lessons.filter(starts_at__gte=now - timedelta(days=30))
    elif range_key == 'month':
        first = timezone.localtime(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        lessons = lessons.filter(starts_at__gte=first)
    lessons = list(lessons)
    students = _students_for(course, viewer)
    # O'quvchi guruhga qabul qilingandan KEYIN o'tgan darslar va dars o'rtasida qabul qilinib kirgan darsi bo'yicha hisoblanadi
    # (`selectors.counts_for` bilan bir xil qoida; oldingi darslar "kelmadi" emas)
    members = {
        e.student_id: e
        for e in Enrollment.objects.filter(course=course, student__in=students, status=Enrollment.Status.APPROVED)
    }

    def eligible(student_id) -> list:
        member = members.get(student_id)
        return [
            x for x in lessons
            if member is None or (student_id, x.id) in attendance or member.member_at(x.began_at)
        ]

    attendance = {
        (a.student_id, a.lesson_id): a
        for a in Attendance.objects.filter(
            lesson__in=lessons, student__in=students, joined_at__isnull=False,
        )
    }
    events: dict = {}
    for event in FocusEvent.objects.filter(lesson__in=lessons, student__in=students).order_by('created_at'):
        events.setdefault((event.student_id, event.lesson_id), []).append(event)

    rows, totals = [], {'attended': 0, 'present': 0.0, 'focused': 0.0, 'exits': 0, 'possible': 0}
    for student in students:
        attended, present, focused, exits = 0, 0.0, 0.0, 0
        own = eligible(student.id)
        for lesson in own:
            record = attendance.get((student.id, lesson.id))
            if record is None:
                continue
            attended += 1
            end = record.left_at or _lesson_end(lesson)
            seconds = max(0.0, (end - record.joined_at).total_seconds())
            away = min(seconds, _away_seconds(events.get((student.id, lesson.id), []), record.joined_at, end))
            present += seconds
            focused += seconds - away
            exits += sum(1 for e in events.get((student.id, lesson.id), []) if e.kind == FocusEvent.Kind.EXIT)
        rows.append({
            'id': str(student.id), 'name': _name(student),
            'attendance_percent': _percent(attended, len(own)) if own else 0,
            'focus_percent': _percent(focused, present),
            'attended_count': attended,
            'lesson_count': len(own),  # shu o'quvchiga tegishli tugagan darslar (qo'shilgunicha o'tganlari kirmaydi)
            # tanlangan davrdagi barcha tugagan darslar bo'yicha oynadan chiqishlar jami
            'focus_exits': exits,
        })
        totals['attended'] += attended
        totals['possible'] += len(own)
        totals['present'] += present
        totals['focused'] += focused
        totals['exits'] += exits
    return {
        'attendance_percent': _percent(totals['attended'], totals['possible']) if totals['possible'] else 0,
        'focus_percent': _percent(totals['focused'], totals['present']),
        'lesson_count': len(lessons),
        'focus_exits': totals['exits'],
        'students': rows,
    }
