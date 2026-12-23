"""Ota-ona uchun farzand statistikasi (BACKEND_OTA_ONA.md 2, 9, 17-bandlar).

Ta'riflar — bir joyda, ota-ona va o'quvchi bir xil raqamni ko'rsin:
  - davomat % = davrda tugagan (FINISHED) darslardan o'quvchi qatnashgani (`Attendance.joined_at` bor). Dars o'quvchi
    tasdiqlangan yozilgan kurslardan.
  - ball (10 ballik) = tasdiqlangan (DONE) uy vazifalarining ENG SO'NGGI topshirig'i `overall_score` (0-100) / 10.
    Mock/test/imtihon natijalari ballga KIRMAYDI. Davrga o'qituvchi tasdiqlagan payt (`reviewed_at`, bo'lmasa `checked_at`/
    `created_at`) bo'yicha joylanadi.
  - vazifalar = davrda muddati (`due_at`, yo'q bo'lsa yaratilgan sana) tushgan FAOL vazifalar; topshirilgan = o'quvchida
    topshirig'i bor. `due_soon` — keyingi 24 soatda muddati keladigan, hali topshirilmagan vazifalar.
  - "darsda" vaqti = shu haftada qatnashgan darslarda kirgan-chiqqan oralig'i (chiqmagan bo'lsa dars oxirigacha).
Davomat/faollik bilan bog'liq maydonlar `analytics` roziligi o'chiq bo'lsa yopiladi (403 `consent_required` yoki `restricted`).
"""
import math
from datetime import timedelta

from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Value
from django.utils import timezone

from apps.accounts import consent
from apps.accounts.models import Consent, ParentChildLink, User
from apps.homework.models import Assignment, Submission
from apps.homework.selectors import for_students
from apps.lessons.models import Attendance, Enrollment, Lesson

SCALE = 10
TREND_WEEKS = 6
DUE_SOON_HOURS = 24


# ── vaqt oraliqlari (mahalliy vaqt bo'yicha) ───────────────────────────────

def _local_midnight(dt):
    return timezone.localtime(dt).replace(hour=0, minute=0, second=0, microsecond=0)


def month_start(now, offset: int = 0):
    """Oyning birinchi kuni 00:00 (mahalliy); `offset=-1` — o'tgan oy."""
    local = _local_midnight(now).replace(day=1)
    index = local.year * 12 + (local.month - 1) + offset
    return local.replace(year=index // 12, month=index % 12 + 1)


def week_start(now, offset: int = 0):
    """Dushanba 00:00 (mahalliy); `offset=-1` — o'tgan hafta."""
    local = _local_midnight(now)
    return local - timedelta(days=local.weekday()) + timedelta(weeks=offset)


def bounds(period: str, now, offset: int = 0):
    if period == 'week':
        start = week_start(now, offset)
        return start, start + timedelta(weeks=1)
    start = month_start(now, offset)
    return start, month_start(now, offset + 1)


# ── hisoblash qismlari ─────────────────────────────────────────────────────

def _lesson_end(lesson: Lesson):
    return lesson.began_at + timedelta(minutes=lesson.duration_min)


def finished_lessons_for(student: User, start, end):
    """O'quvchining tugagan darslari: guruhga QABUL QILINGANDAN keyingilari va dars o'rtasida qabul qilinib kirgani
    (`selectors.counts_for`; qolgan oldingi darslar "kelmadi" emas)."""
    from django.db.models import F, OuterRef

    from apps.lessons.selectors import began_at_expr, counts_for

    # Barcha shart BITTA filter() da: aks holda ko'p-qiymatli bog'lanish boshqa o'quvchilarning yozuvlariga ham mos kelib qoladi
    return Lesson.objects.annotate(_moment=began_at_expr()).filter(
        counts_for(F('_moment'), lesson=OuterRef('pk'), student=student, prefix='course__enrollments__'),
        is_deleted=False, status=Lesson.Status.FINISHED, starts_at__gte=start, starts_at__lt=end,
        course__enrollments__student=student, course__enrollments__status=Enrollment.Status.APPROVED,
    ).distinct()


_finished_lessons = finished_lessons_for


def _ids_per_student(students: list, queryset_for) -> dict:
    """`{o'quvchi_id: [id]}` — har o'quvchiga yozilgan so'rovlar BITTA `UNION ALL` bo'lib ketadi: bitta o'quvchining qoidasi
    (`queryset_for`) qayta yozilmaydi, so'rovlar soni o'quvchilar soni bilan o'smaydi."""
    found = {student.pk: [] for student in students}
    if not students:
        return found
    first, *rest = [
        queryset_for(student).order_by().annotate(_who=Value(index, output_field=IntegerField())).values_list('_who', 'id')
        for index, student in enumerate(students)
    ]
    for index, pk in (first.union(*rest, all=True) if rest else first):
        found[students[index].pk].append(pk)
    return found


def attendance_many(students: list, start, end) -> dict:
    """`{o'quvchi_id: {attended, total, percent}}`."""
    lessons = _ids_per_student(students, lambda student: _finished_lessons(student, start, end))
    everything = {pk for ids in lessons.values() for pk in ids}
    joined = set(
        Attendance.objects.filter(student__in=students, lesson_id__in=everything, joined_at__isnull=False)
        .values_list('student_id', 'lesson_id')
    ) if everything else set()
    result = {}
    for student_id, ids in lessons.items():
        attended = sum(1 for pk in ids if (student_id, pk) in joined)
        result[student_id] = {'attended': attended, 'total': len(ids), 'percent': round(attended * 100 / len(ids)) if ids else None}
    return result


def attendance_in(student: User, start, end) -> dict:
    return attendance_many([student], start, end)[student.pk]


def _latest_done_scores_many(students: list, course_id=None) -> dict:
    """`{o'quvchi_id: [(vaqt, ball_10lik, assignment_id, course_id)]}` — har vazifaning ENG SO'NGGI tasdiqlangan topshirig'i."""
    qs = Submission.objects.filter(student__in=students).order_by('student_id', 'assignment_id', '-created_at').values(
        'student_id', 'assignment_id', 'assignment__course_id', 'status', 'overall_score', 'reviewed_at', 'checked_at', 'created_at',
    )
    if course_id:
        qs = qs.filter(assignment__course_id=course_id)
    latest, rows = set(), {student.pk: [] for student in students}
    for row in qs:
        key = (row['student_id'], row['assignment_id'])
        if key in latest:
            continue
        latest.add(key)
        if row['status'] == Submission.Status.DONE and row['overall_score'] is not None:
            rows[row['student_id']].append((row['reviewed_at'] or row['checked_at'] or row['created_at'], row['overall_score'] / 10, row['assignment_id'], row['assignment__course_id']))
    return rows


def _latest_done_scores(student: User, course_id=None) -> list:
    return _latest_done_scores_many([student], course_id)[student.pk]


def _average(scores, start=None, end=None):
    values = [score for at, score, *_rest in scores if (start is None or start <= at < end)]
    return round(sum(values) / len(values), 1) if values else None


def _assignments_in_many(students: list, start, end) -> dict:
    """`{o'quvchi_id: (davrda muddati tushgan faol vazifa id'lari, topshirilganlari)}`."""
    due_here = Q(due_at__gte=start, due_at__lt=end) | Q(due_at__isnull=True, created_at__gte=start, created_at__lt=end)

    def mine(student):
        courses = Enrollment.objects.filter(student=student, status=Enrollment.Status.APPROVED).values('course_id')
        return for_students(Assignment.objects.filter(
            course_id__in=courses, status=Assignment.Status.ACTIVE), [student.pk]).filter(due_here)

    assigned = _ids_per_student(students, mine)
    everything = {pk for ids in assigned.values() for pk in ids}
    done = set(
        Submission.objects.filter(student__in=students, assignment_id__in=everything).values_list('student_id', 'assignment_id')
    ) if everything else set()
    return {student_id: (ids, {pk for pk in ids if (student_id, pk) in done}) for student_id, ids in assigned.items()}


def _assignments_in(student: User, start, end):
    return _assignments_in_many([student], start, end)[student.pk]


def _due_soon(student: User, now) -> int:
    courses = Enrollment.objects.filter(student=student, status=Enrollment.Status.APPROVED).values('course_id')
    ids = list(for_students(Assignment.objects.filter(
        course_id__in=courses, status=Assignment.Status.ACTIVE, due_at__gt=now, due_at__lte=now + timedelta(hours=DUE_SOON_HOURS),
    ), [student.pk]).values_list('id', flat=True))
    if not ids:
        return 0
    return len(set(ids) - set(Submission.objects.filter(student=student, assignment_id__in=ids).values_list('assignment_id', flat=True)))


def week_minutes(student: User, now) -> int:
    start, end = bounds('week', now)
    total = 0.0
    for record in Attendance.objects.filter(student=student, joined_at__gte=start, joined_at__lt=end).select_related('lesson'):
        stop = record.left_at or min(now, _lesson_end(record.lesson))
        total += max(0.0, (stop - record.joined_at).total_seconds())
    return round(total / 60)


def score_trend(scores, now, weeks: int = TREND_WEEKS) -> list:
    result = []
    for back in range(weeks - 1, -1, -1):
        start, end = bounds('week', now, -back)
        result.append({'week_start': timezone.localtime(start).date().isoformat(), 'average': _average(scores, start, end)})
    return result


# ── ochiq funksiyalar ──────────────────────────────────────────────────────

def child_summary(*, viewer: User, student_id, now=None) -> dict:
    """GET /analytics/child/<id>/summary/ — to'rt kartochka + 6 haftalik ball dinamikasi."""
    student = consent.approved_child(viewer, student_id)
    consent.require(student, Consent.Kind.ANALYTICS)
    now = now or timezone.now()
    this_start, this_end = bounds('month', now)
    prev_start, prev_end = bounds('month', now, -1)
    this_att, prev_att = attendance_in(student, this_start, this_end), attendance_in(student, prev_start, prev_end)
    scores = _latest_done_scores(student)
    average, previous = _average(scores, this_start, this_end), _average(scores, prev_start, prev_end)
    assignments, submitted = _assignments_in(student, this_start, this_end)
    return {
        'student_id': str(student.pk),
        'attendance': {
            'month_percent': this_att['percent'], 'attended': this_att['attended'], 'total': this_att['total'],
            'delta_percent': (this_att['percent'] - prev_att['percent']) if this_att['percent'] is not None and prev_att['percent'] is not None else None,
        },
        'score': {
            'average': average, 'scale': SCALE,
            'delta': round(average - previous, 1) if average is not None and previous is not None else None,
        },
        'homework': {'total': len(assignments), 'submitted': len(submitted), 'due_soon': _due_soon(student, now)},
        'week_minutes': week_minutes(student, now),
        'score_trend': score_trend(scores, now),
    }


SCORE_RANGES = ('8w', '6m', 'all')


def _score_points(student: User) -> list:
    """Ball tarixi nuqtalari: uy vazifasi (tasdiqlangan, eng so'nggi topshiriq), test (har testning eng so'nggi urinishi) va
    mock imtihon (natijasi ochiq bo'lgan). Hammasi 10 ballik shkalada."""
    from apps.exams import services as exam_services
    from apps.exams.models import ExamAttempt
    from apps.quizzes.models import QuizAttempt
    from apps.quizzes.selectors import names_in_course

    points = []
    latest = set()
    homework = Submission.objects.filter(student=student).select_related('assignment').order_by('assignment_id', '-created_at')
    for sub in homework:
        if sub.assignment_id in latest:
            continue
        latest.add(sub.assignment_id)
        if sub.status == Submission.Status.DONE and sub.overall_score is not None:
            points.append({
                'date': sub.reviewed_at or sub.checked_at or sub.created_at, 'kind': 'homework',
                'title': sub.assignment.title, 'score_10': round(sub.overall_score / 10, 1),
            })
    seen_quizzes = set()
    names = names_in_course(QuizAttempt.objects.filter(student=student).values('quiz__course_id'))
    for attempt in QuizAttempt.objects.filter(student=student, max_score__gt=0).select_related('quiz').order_by('-created_at'):
        if attempt.quiz_id in seen_quizzes:
            continue
        seen_quizzes.add(attempt.quiz_id)
        points.append({
            'date': attempt.created_at, 'kind': 'quiz', 'title': names[attempt.quiz_id],
            'score_10': round(attempt.score * 10 / attempt.max_score, 1),
        })
    member_of = set(Enrollment.objects.filter(student=student, status=Enrollment.Status.APPROVED).values_list('course_id', flat=True))
    attempts = [
        attempt for attempt in ExamAttempt.objects.filter(student=student).select_related('exam').prefetch_related('exam__sections')
        if attempt.exam.course_id in member_of
    ]
    totals = exam_services.own_totals(attempts)  # natija ochiq bo'lmagan (imtihon tugamagan) urinish kirmaydi
    for attempt in attempts:
        total = totals.get(attempt.pk)
        if total and total.get('score') is not None and total.get('max'):
            points.append({
                'date': attempt.finished_at or attempt.exam.ends_at, 'kind': 'exam', 'title': attempt.exam.title,
                'score_10': round(total['score'] * 10 / total['max'], 1),
            })
    return sorted(points, key=lambda p: p['date'])


def _bucket_averages(points: list) -> dict:
    by_kind = {}
    for kind in ('homework', 'quiz', 'exam'):
        values = [p['score_10'] for p in points if p['kind'] == kind]
        by_kind[kind] = round(sum(values) / len(values), 1) if values else None
    values = [p['score_10'] for p in points]
    return {'overall': round(sum(values) / len(values), 1) if values else None, **by_kind, 'count': len(points)}


def child_scores(*, viewer: User, student_id, range_key: str = '8w', now=None) -> dict:
    """GET /analytics/child/<id>/scores/?range=8w|6m|all — ball tarixi: uy vazifasi + test + mock imtihon (10 ballik),
    davrlar bo'yicha o'rtachalar (8w — haftalar, 6m va all — oylar). `analytics` roziligi o'chiq bo'lsa 403."""
    from rest_framework.exceptions import ValidationError

    if range_key not in SCORE_RANGES:
        raise ValidationError({'range': "8w, 6m yoki all bo'lishi kerak."})
    student = consent.approved_child(viewer, student_id)
    consent.require(student, Consent.Kind.ANALYTICS)
    now = now or timezone.now()
    points = _score_points(student)
    if range_key == '8w':
        first, step, count = week_start(now, -7), 'week', 8
    elif range_key == '6m':
        first, step, count = month_start(now, -5), 'month', 6
    else:
        earliest = timezone.localtime(points[0]['date']) if points else timezone.localtime(now)
        first = month_start(earliest)
        count = min(24, max(1, (month_start(now).year - first.year) * 12 + month_start(now).month - first.month + 1))
        if count == 24:  # juda uzoq tarix — oxirgi 24 oy
            first = month_start(now, -23)
        step = 'month'
    in_range = [p for p in points if p['date'] >= first]
    periods = []
    for index in range(count):
        if step == 'week':
            start, end = first + timedelta(weeks=index), first + timedelta(weeks=index + 1)
        else:
            start, end = month_start(first, index), month_start(first, index + 1)
        bucket = [p for p in in_range if start <= p['date'] < end]
        periods.append({'start': timezone.localtime(start).date().isoformat(), **_bucket_averages(bucket)})
    return {
        'student_id': str(student.pk), 'range': range_key, 'scale': SCALE, 'period_type': step,
        'summary': _bucket_averages(in_range), 'periods': periods, 'points': in_range,
    }


def children_summary(*, viewer: User, period: str, now=None) -> list:
    """GET /analytics/children/summary/?period=week|month — barcha tasdiqlangan farzandlar bitta javobda (N+1 yo'q)."""
    now = now or timezone.now()
    start, end = bounds(period, now)
    month_from, month_to = bounds('month', now)
    links = (
        ParentChildLink.objects.filter(parent=viewer, status=ParentChildLink.Status.APPROVED)
        .select_related('student').order_by('student__first_name', 'student__username')
    )
    students = [link.student for link in links]
    denied = consent.denied_student_ids([s.pk for s in students], Consent.Kind.ANALYTICS)
    visible = [s for s in students if s.pk not in denied]
    # hamma farzand uchun bir xil sonli so'rov: har biri oldin hisoblab olinadi, sikl faqat yig'adi
    all_scores = _latest_done_scores_many(students)
    work = _assignments_in_many(students, start, end)
    groups = dict(
        Enrollment.objects.filter(student__in=students, status=Enrollment.Status.APPROVED)
        .order_by().values_list('student_id').annotate(total=Count('pk'))
    )
    month_attendance = attendance_many(visible, month_from, month_to)
    period_attendance = attendance_many(visible, start, end)
    attended_totals = dict(
        Attendance.objects.filter(student__in=visible, joined_at__isnull=False)
        .order_by().values_list('student_id').annotate(total=Count('lesson_id', distinct=True))
    )
    newest = Attendance.objects.filter(student=OuterRef('pk'), joined_at__isnull=False).order_by('-joined_at').values('pk')[:1]
    last_visits = {
        row.student_id: row for row in Attendance.objects.filter(
            pk__in=User.objects.filter(pk__in=[s.pk for s in visible]).annotate(_last=Subquery(newest)).values('_last'),
        ).select_related('lesson', 'lesson__course')
    }
    rows = []
    for student in students:
        restricted = student.pk in denied
        scores = all_scores[student.pk]
        assignments, submitted = work[student.pk]
        row = {
            'student_id': str(student.pk),
            'groups_count': groups.get(student.pk, 0),
            'restricted': restricted,
            'attendance': None, 'last_visit': None,
            'homework': {'period_submitted': len(submitted), 'period_total': len(assignments)},
            'score': {'average': _average(scores), 'period_average': _average(scores, start, end), 'scale': SCALE},
        }
        if not restricted:
            row['attendance'] = {
                'month_percent': month_attendance[student.pk]['percent'], 'period_percent': period_attendance[student.pk]['percent'],
                'attended_total': attended_totals.get(student.pk, 0),
            }
            last = last_visits.get(student.pk)
            if last is not None:
                row['last_visit'] = {
                    'lesson_id': str(last.lesson_id), 'course_title': last.lesson.course.title,
                    'lesson_title': last.lesson.title, 'joined_at': last.joined_at,
                }
        rows.append(row)
    return rows


def _course_scores(course_id, start=None, end=None) -> dict:
    """{student_id: o'rtacha ball} — shu kursning har bir o'quvchisi (tasdiqlangan yozilgan) uchun; ballsizlar kirmaydi."""
    result = {}
    for student in User.objects.filter(enrollments__course_id=course_id, enrollments__status=Enrollment.Status.APPROVED).distinct():
        average = _average(_latest_done_scores(student, course_id), start, end)
        if average is not None:
            result[student.pk] = average
    return result


def _rank_of(scores: dict, student_pk):
    if student_pk not in scores:
        return None
    return 1 + sum(1 for value in scores.values() if value > scores[student_pk])  # teng ballar bir xil o'rin


def child_rank(*, viewer: User, student_id, course_id, month=None, now=None) -> dict:
    """GET /analytics/child/<id>/rank/?course=&month=YYYY-MM — guruhdagi o'rin (faqat ball bo'yicha; boshqalarning ballari chiqmaydi)."""
    from rest_framework.exceptions import NotFound, ValidationError

    student = consent.approved_child(viewer, student_id)
    if not Enrollment.objects.filter(student=student, course_id=course_id, status=Enrollment.Status.APPROVED).exists():
        raise NotFound('Kurs topilmadi.')
    now = now or timezone.now()
    if month:
        try:
            year, mon = (int(part) for part in month.split('-'))
            anchor = timezone.localtime(now).replace(year=year, month=mon, day=1, hour=0, minute=0, second=0, microsecond=0)
            month_start(anchor, -1), month_start(anchor, 1)  # qo'shni oylar ham sana chegarasida bo'lsin
        except (ValueError, TypeError, OverflowError):
            raise ValidationError({'month': "YYYY-MM ko'rinishida bo'lishi kerak."})
    else:
        anchor = month_start(now)
    this_from, this_to = anchor, month_start(anchor, 1)
    prev_from, prev_to = month_start(anchor, -1), anchor
    now_scores = _course_scores(course_id, this_from, this_to)
    rank = _rank_of(now_scores, student.pk)
    prev_rank = _rank_of(_course_scores(course_id, prev_from, prev_to), student.pk)
    total = len(now_scores)
    return {
        'student_id': str(student.pk), 'course_id': str(course_id), 'month': timezone.localtime(anchor).strftime('%Y-%m'),
        'rank': rank, 'total': total,
        'top_percent': math.ceil(rank * 100 / total) if rank and total else None,          # "Top 25%"
        'percentile': round((total - rank) * 100 / total) if rank and total else None,      # shundan pastroq o'quvchilar ulushi
        'delta': (prev_rank - rank) if rank is not None and prev_rank is not None else None,  # musbat = yuqoriga ko'tarildi
    }
