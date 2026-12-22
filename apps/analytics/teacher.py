"""O'qituvchi tahlili: umumiy ko'rinish, bitta guruh va bitta o'quvchi (2026-12-19).

Uchala endpoint BITTA hisoblagichdan (`_Data` + `_measure`) foydalanadi, shuning uchun raqamlar ekranlar orasida bir xil.
So'rovlar soni guruh va o'quvchilar soniga bog'liq emas. Hamma foizlar 0-100, ma'lumot bo'lmasa `null` (0 emas).

Ta'riflar (tanlangan davrda):
  - davomat = qatnashgan darslar / o'quvchi guruhda bo'lgan paytdagi tugagan darslar. Dars ketayotganda qo'shilib qatnashgan
    o'quvchining darsi ham sanaladi.
  - vazifa bajarish = topshirilgan / muddati davrga tushgan (muddatsiz bo'lsa — berilgan sanasi) faol vazifalar; muddati hali
    kelmagani sanalmaydi. `error` (texnik xato) topshirilgan hisoblanmaydi. O'z vaqtida = birinchi topshiriq muddatgacha.
  - ball = tasdiqlangan uy vazifalari (eng so'nggi topshiriq) va testlar (eng so'nggi urinish) foizlarining o'rtachasi.
  - farq (`deltas`) = xuddi shu uzunlikdagi oldingi davrga nisbatan; `range=all` da `null`.
"""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Avg, Count, F, Q
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import NotFound

from apps.accounts.models import User
from apps.homework.models import Assignment, Submission
from apps.lessons.models import Attendance, Course, Enrollment, FocusEvent, Lesson, LessonRating
from apps.quizzes.models import AnswerResponse, Question, Quiz, QuizAttempt
from apps.quizzes.selectors import names_in_course

from .selectors import _add_months, _format_label

# davr: (kunlar, dinamika ustunlari soni)
RANGES = {'7d': (7, 7), '30d': (30, 6), '90d': (90, 9), 'all': (None, 12)}
MAIN_KEYS = ('attendance_rate', 'homework_completion', 'score')
LIST_LIMIT = 30
ATTENTION_LIMIT = 10
TOP_LIMIT = 5
WEAK_QUESTIONS = 5

# "E'tibor kerak" chegaralari
LOW_ATTENDANCE, LOW_HOMEWORK, LOW_SCORE, SCORE_DROP, ABSENCE_STREAK = 70, 60, 50, 15, 3
MIN_ITEMS = 2  # bitta dars yoki bitta vazifaga qarab xulosa chiqarilmaydi


def _rate(part, whole):
    return round(part * 100 / whole, 1) if whole else None


def _mean(values):
    return round(sum(values) / len(values), 1) if values else None


def _delta(current, previous):
    return round(current - previous, 1) if current is not None and previous is not None else None


class _Period:
    """Davr va oldingi (solishtiriladigan) davr. Kunlar Toshkent vaqti bo'yicha yarim tundan boshlanadi, bugun ham kiradi."""

    def __init__(self, key: str, now=None):
        self.key, self.now = key, timezone.localtime(now or timezone.now())
        midnight = self.now.replace(hour=0, minute=0, second=0, microsecond=0)
        days, count = RANGES[key]
        self.end = self.now + timedelta(microseconds=1)
        if days is None:
            self.start = self.previous = None
            first = midnight.replace(day=1)
            self.edges = [_add_months(first, i - count + 1) for i in range(count + 1)]
            self.labels = [_format_label('month', edge) for edge in self.edges[:-1]]
        else:
            self.start = midnight - timedelta(days=days - 1)
            self.previous = self.start - timedelta(days=days)
            step = days // count
            self.edges = [self.start + timedelta(days=step * i) for i in range(count + 1)]
            self.labels = [_format_label('day', edge) for edge in self.edges[:-1]]

    def has(self, moment) -> bool:
        return (self.start is None or moment >= self.start) and moment < self.end

    def had(self, moment) -> bool:
        return self.start is not None and self.previous <= moment < self.start


class _Row:
    """Bitta o'quvchining bitta guruhdagi hodisalari."""

    def __init__(self, enrollment):
        self.enrollment, self.student, self.course_id = enrollment, enrollment.student, enrollment.course_id
        self.lessons = []   # (vaqt, qatnashdimi, dars)
        self.homework = []  # (muddat, topshirdimi, o'z vaqtidami | None, vazifa)
        self.quizzes = []   # (muddat, yechdimi, test)
        self.scores = []    # (vaqt, foiz, 'homework' | 'quiz', manba_id)
        self.grades = []    # (vaqt, 1-5)


class _Data:
    """Berilgan guruhlar bo'yicha hamma xom ma'lumot (o'zgarmas sonli so'rovda): tanlangan va oldingi davr."""

    def __init__(self, courses: list, period: _Period):
        self.courses, self.period = courses, period
        self.ids = [course.id for course in courses]
        self.rows = [_Row(e) for e in Enrollment.objects.filter(
            course_id__in=self.ids, status=Enrollment.Status.APPROVED, student__is_active=True,
        ).select_related('student')]
        self.by_key = {(row.course_id, row.student.id): row for row in self.rows}
        self.by_course = defaultdict(list)
        for row in self.rows:
            self.by_course[row.course_id].append(row)
        self._load_lessons()
        self._load_homework()
        self._load_quizzes()

    def _since(self, *fields, also: Q | None = None) -> Q:
        """Maydonlardan biri oldingi davr boshidan keyin (yoki `also`). `range=all` da cheklov yo'q."""
        since = self.period.previous
        if since is None:
            return Q()
        condition = also or Q()
        for field in fields:
            condition |= Q(**{f'{field}__gte': since})
        return condition

    def _load_lessons(self):
        self.lessons = list(Lesson.objects.filter(
            self._since('starts_at'), course_id__in=self.ids, starts_at__lt=self.period.end,
            status__in=(Lesson.Status.FINISHED, Lesson.Status.CANCELLED),
        ).order_by('starts_at'))
        finished = [lesson for lesson in self.lessons if lesson.status == Lesson.Status.FINISHED]
        attended = set(Attendance.objects.filter(
            lesson__in=finished, joined_at__isnull=False).values_list('lesson_id', 'student_id'))
        self.lesson_totals = {}  # dars_id -> (qatnashgan, kutilgan)
        for lesson in finished:
            moment, came, expected = lesson.began_at, 0, 0
            for row in self.by_course[lesson.course_id]:
                present = (lesson.id, row.student.id) in attended
                if present or row.enrollment.member_at(moment):
                    row.lessons.append((lesson.starts_at, present, lesson))
                    expected += 1
                    came += present
            self.lesson_totals[lesson.id] = (came, expected)

    @staticmethod
    def _audience(model, ids, field: str) -> dict:
        """{vazifa yoki test id: faqat berilgan o'quvchilar} — yozuv yo'q bo'lsa guruhdagi hammaga berilgan."""
        audience = defaultdict(set)
        for item_id, user_id in model.assigned_students.through.objects.filter(
                **{f'{field}__in': ids}).values_list(field, 'user_id'):
            audience[item_id].add(user_id)
        return audience

    @staticmethod
    def _is_for(row: _Row, item, audience: dict) -> bool:
        only = audience.get(item.id)
        return (not only or row.student.id in only) and row.enrollment.member_at(item.moment)

    def _load_homework(self):
        self.assignments = list(Assignment.objects.filter(course_id__in=self.ids, status=Assignment.Status.ACTIVE).annotate(
            moment=Coalesce('due_at', 'published_at', 'created_at'),
        ).filter(self._since('moment'), moment__lt=self.period.end).only('id', 'course_id', 'title', 'due_at').order_by('moment'))
        ids = [a.id for a in self.assignments]
        submissions = Submission.objects.filter(
            self._since('created_at', 'reviewed_at', also=Q(assignment_id__in=ids)),
            assignment__course_id__in=self.ids, assignment__status=Assignment.Status.ACTIVE,
        ).exclude(status=Submission.Status.ERROR).order_by('created_at').values(
            'assignment_id', 'assignment__course_id', 'assignment__grading', 'student_id', 'status',
            'overall_score', 'grade_value', 'created_at', 'reviewed_at',
        )
        first, self.latest_submissions, self.review_hours = {}, {}, []
        for sub in submissions:
            key = (sub['assignment_id'], sub['student_id'])
            first.setdefault(key, sub['created_at'])
            self.latest_submissions[key] = sub
            if sub['reviewed_at'] and self.period.has(sub['reviewed_at']):
                self.review_hours.append((sub['reviewed_at'] - sub['created_at']).total_seconds() / 3600)
        for (assignment_id, student_id), sub in self.latest_submissions.items():
            row = self.by_key.get((sub['assignment__course_id'], student_id))
            if row is None or sub['status'] != Submission.Status.DONE:
                continue
            at = sub['reviewed_at'] or sub['created_at']
            if sub['overall_score'] is not None:
                row.scores.append((at, sub['overall_score'], 'homework', assignment_id))
            if sub['grade_value'] is not None and sub['assignment__grading'] == Assignment.Grading.FIVE:
                row.grades.append((at, sub['grade_value']))

        audience = self._audience(Assignment, ids, 'assignment_id')
        self.assignment_totals = {}  # vazifa_id -> (topshirgan, kutilgan)
        for item in self.assignments:
            done, expected = 0, 0
            for row in self.by_course[item.course_id]:
                sent_at = first.get((item.id, row.student.id))
                if sent_at is None and not self._is_for(row, item, audience):
                    continue
                on_time = sent_at <= item.due_at if sent_at and item.due_at else None
                row.homework.append((item.moment, sent_at is not None, on_time, item))
                expected += 1
                done += sent_at is not None
            self.assignment_totals[item.id] = (done, expected)

    def _load_quizzes(self):
        self.quizzes = list(Quiz.objects.filter(course_id__in=self.ids, status=Quiz.Status.PUBLISHED).annotate(
            moment=Coalesce('due_at', 'opens_at', 'created_at'),
        ).filter(self._since('moment'), moment__lt=self.period.end).order_by('moment'))
        ids = [q.id for q in self.quizzes]
        latest = {}
        for attempt in QuizAttempt.objects.filter(
                self._since('created_at', also=Q(quiz_id__in=ids)), quiz__course_id__in=self.ids, max_score__gt=0,
        ).order_by('created_at').values('quiz_id', 'quiz__course_id', 'student_id', 'score', 'max_score', 'created_at'):
            latest[attempt['quiz_id'], attempt['student_id']] = attempt
        for (quiz_id, student_id), attempt in latest.items():
            row = self.by_key.get((attempt['quiz__course_id'], student_id))
            if row is not None:
                row.scores.append((attempt['created_at'], attempt['score'] * 100 / attempt['max_score'], 'quiz', quiz_id))

        audience = self._audience(Quiz, ids, 'quiz_id')
        self.quiz_totals = {}  # test_id -> (yechgan, kutilgan)
        for quiz in self.quizzes:
            taken, expected = 0, 0
            for row in self.by_course[quiz.course_id]:
                done = (quiz.id, row.student.id) in latest
                if not done and not self._is_for(row, quiz, audience):
                    continue
                row.quizzes.append((quiz.moment, done, quiz))
                expected += 1
                taken += done
            self.quiz_totals[quiz.id] = (taken, expected)


def _measure(rows, within) -> dict:
    """Asosiy ko'rsatkichlar: berilgan qatorlar (guruh yoki bitta o'quvchi) va davr (`within(vaqt)`) bo'yicha."""
    lessons = [present for row in rows for at, present, _lesson in row.lessons if within(at)]
    homework = [(sent, on_time) for row in rows for at, sent, on_time, _item in row.homework if within(at)]
    quizzes = [done for row in rows for at, done, _quiz in row.quizzes if within(at)]
    scores = [(value, kind) for row in rows for at, value, kind, _id in row.scores if within(at)]
    grades = [value for row in rows for at, value in row.grades if within(at)]
    timed = [on_time for _sent, on_time in homework if on_time is not None]
    submitted = sum(sent for sent, _on_time in homework)
    return {
        'attendance_rate': _rate(sum(lessons), len(lessons)),
        'lessons_attended': sum(lessons), 'lessons_total': len(lessons),
        'homework_completion': _rate(submitted, len(homework)),
        'homework_submitted': submitted, 'homework_total': len(homework),
        'homework_on_time_rate': _rate(sum(timed), len(timed)),
        'quizzes_taken': sum(quizzes), 'quizzes_total': len(quizzes),
        'score': _mean([value for value, _kind in scores]),
        'homework_score': _mean([value for value, kind in scores if kind == 'homework']),
        'quiz_score': _mean([value for value, kind in scores if kind == 'quiz']),
        'score_count': len(scores),
        'grade_avg': _mean(grades),
    }


def _deltas(rows, period: _Period, current: dict) -> dict:
    if period.start is None:
        return dict.fromkeys(MAIN_KEYS)
    previous = _measure(rows, period.had)
    return {key: _delta(current[key], previous[key]) for key in MAIN_KEYS}


def _trends(rows, period: _Period) -> dict:
    result = {'labels': period.labels, **{key: [] for key in MAIN_KEYS}}
    for start, end in zip(period.edges, period.edges[1:]):
        values = _measure(rows, lambda at, start=start, end=end: start <= at < end)
        for key in MAIN_KEYS:
            result[key].append(values[key])
    return result


def _grades(rows, period: _Period) -> dict:
    """5 ballik baholar taqsimoti: `{"5": n, ..., "1": n}` (kasr baho yaqin butunga)."""
    counts = {str(i): 0 for i in range(5, 0, -1)}
    for row in rows:
        for at, value in row.grades:
            if period.has(at):
                counts[str(min(5, max(1, int(value + 0.5))))] += 1
    return counts


def _reasons(row: _Row, period: _Period, stats: dict) -> list:
    """O'quvchiga nega e'tibor kerak: `[{code, value, message}]`; hammasi joyida bo'lsa bo'sh."""
    reasons = []

    def add(code, value, message):
        reasons.append({'code': code, 'value': value, 'message': message})

    streak = 0
    for at, present, _lesson in reversed(row.lessons):
        if present or not period.has(at):
            break
        streak += 1
    if streak >= ABSENCE_STREAK:
        add('absence_streak', streak, _("Ketma-ket %(n)s ta darsga kelmadi") % {'n': streak})
    if stats['lessons_total'] >= MIN_ITEMS and stats['attendance_rate'] < LOW_ATTENDANCE:
        add('low_attendance', stats['attendance_rate'], _("Davomati past: %(n)s%%") % {'n': round(stats['attendance_rate'])})
    if stats['homework_total'] >= MIN_ITEMS and stats['homework_completion'] < LOW_HOMEWORK:
        missed = stats['homework_total'] - stats['homework_submitted']
        add('missing_homework', missed, _("%(n)s ta vazifani topshirmagan") % {'n': missed})
    if stats['score_count'] >= MIN_ITEMS and stats['score'] < LOW_SCORE:
        add('low_score', stats['score'], _("O'rtacha bali past: %(n)s%%") % {'n': round(stats['score'])})
    if stats['score_count'] >= MIN_ITEMS:
        before = _measure([row], period.had)
        if before['score_count'] >= MIN_ITEMS and before['score'] - stats['score'] >= SCORE_DROP:
            drop = round(before['score'] - stats['score'], 1)
            add('score_drop', drop, _("O'rtacha bali %(n)s foizga tushdi") % {'n': round(drop)})
    return reasons


def _person(user: User) -> dict:
    return {
        'id': str(user.id), 'name': user.get_full_name() or user.username, 'username': user.username,
        'avatar': user.avatar.url if user.avatar else None,
    }


def _student_row(row: _Row, period: _Period) -> dict:
    stats = _measure([row], period.has)
    reasons = _reasons(row, period, stats)
    level = 'medium' if reasons else 'ok'
    if len(reasons) > 1 or any(reason['code'] == 'absence_streak' for reason in reasons):
        level = 'high'
    return {**_person(row.student), **stats, 'deltas': _deltas([row], period, stats), 'attention': level, 'reasons': reasons}


def _rank(students: list) -> None:
    """`rank` — guruhdagi o'rin (ball bo'yicha, teng ball — teng o'rin); bali yo'q o'quvchida `null`."""
    ordered = sorted((s['score'] for s in students if s['score'] is not None), reverse=True)
    for student in students:
        student['rank'] = ordered.index(student['score']) + 1 if student['score'] is not None else None


def _lesson_counts(data: _Data, course_id=None) -> dict:
    lessons = [x for x in data.lessons if data.period.has(x.starts_at) and course_id in (None, x.course_id)]
    finished = [x for x in lessons if x.status == Lesson.Status.FINISHED]
    return {
        'lessons_finished': len(finished), 'lessons_cancelled': len(lessons) - len(finished),
        'teaching_minutes': sum(x.duration_min for x in finished),
    }


def _ratings(data: _Data) -> dict:
    """{kurs_id: (o'rtacha, soni)} — davrda o'tgan darslarga o'quvchilar qo'ygan yulduzlar."""
    rows = LessonRating.objects.filter(
        lesson__course_id__in=data.ids, lesson__is_deleted=False, lesson__starts_at__lt=data.period.end)
    if data.period.start is not None:
        rows = rows.filter(lesson__starts_at__gte=data.period.start)
    return {row['lesson__course_id']: (row['avg'], row['n']) for row in rows.order_by().values('lesson__course_id').annotate(
        avg=Avg('stars'), n=Count('id'))}


def _pending(data: _Data) -> dict:
    """{kurs_id: tekshiruvni kutayotgan topshiriqlar} — hozirgi holat, davrga bog'liq emas."""
    return {row['assignment__course_id']: row['n'] for row in Submission.objects.filter(
        assignment__course_id__in=data.ids, status=Submission.Status.PENDING_REVIEW,
    ).order_by().values('assignment__course_id').annotate(n=Count('id'))}


def _head(period: _Period) -> dict:
    return {'range': period.key, 'from': period.start, 'to': period.now}


def _rating_fields(average, count) -> dict:
    return {'avg_rating': round(average, 1) if average is not None else None, 'rating_count': count}


def overview(teacher: User, range_key: str = '30d', now=None) -> dict:
    """`GET /analytics/teacher/overview/` — hamma faol guruhlar: jami, dinamika, guruhlar solishtiruvi, kimga e'tibor kerak."""
    period = _Period(range_key, now)
    courses = list(Course.objects.filter(teacher=teacher, is_active=True).order_by('title'))
    data = _Data(courses, period)
    ratings, pending = _ratings(data), _pending(data)
    titles = {course.id: course.title for course in courses}

    totals = _measure(data.rows, period.has)
    students = [{**_student_row(row, period), 'course_id': str(row.course_id), 'course_title': titles[row.course_id]}
                for row in data.rows]
    flagged = defaultdict(int)
    for student in students:
        flagged[student['course_id']] += student['attention'] != 'ok'

    groups = []
    for course in courses:
        rows = data.by_course[course.id]
        stats = _measure(rows, period.has)
        groups.append({
            'id': str(course.id), 'title': course.title, 'subject': course.subject, 'kind': course.kind,
            'avatar': course.avatar.url if course.avatar else None, 'students_count': len(rows),
            **stats, 'deltas': _deltas(rows, period, stats), **_lesson_counts(data, course.id),
            **_rating_fields(*ratings.get(course.id, (None, 0))),
            'pending_reviews': pending.get(course.id, 0), 'attention_count': flagged[str(course.id)],
        })

    attention = sorted(
        (s for s in students if s['attention'] != 'ok'),
        key=lambda s: (s['attention'] != 'high', -len(s['reasons']), 101 if s['score'] is None else s['score'], s['name'].lower()),
    )
    top = sorted(
        (s for s in students if s['score_count'] >= MIN_ITEMS),
        key=lambda s: (-s['score'], -(s['attendance_rate'] or 0), s['name'].lower()),
    )
    rating_count = sum(count for _avg, count in ratings.values())
    rating = sum(avg * count for avg, count in ratings.values()) / rating_count if rating_count else None
    return {
        **_head(period),
        'totals': {
            'groups_count': len(courses), 'students_count': len({row.student.id for row in data.rows}),
            **totals, **_lesson_counts(data), **_rating_fields(rating, rating_count),
            'pending_reviews': sum(pending.values()), 'avg_review_hours': _mean(data.review_hours),
            'attention_count': len({s['id'] for s in attention}),
        },
        'deltas': _deltas(data.rows, period, totals),
        'trends': _trends(data.rows, period),
        'grade_distribution': _grades(data.rows, period),
        'groups': groups,
        'attention_students': attention[:ATTENTION_LIMIT],
        'top_students': top[:TOP_LIMIT],
    }


def _weak_questions(data: _Data) -> list:
    """Eng ko'p xato qilingan savollar (kamida 3 ta javob, to'g'ri javob ulushi 60% dan past)."""
    answers = AnswerResponse.objects.filter(
        attempt__quiz__course_id__in=data.ids, attempt__created_at__lt=data.period.end,
        attempt__student_id__in=[row.student.id for row in data.rows],
    ).exclude(question__type=Question.Type.ESSAY)  # insho avtomatik baholanmaydi
    if data.period.start is not None:
        answers = answers.filter(attempt__created_at__gte=data.period.start)
    rows = list(answers.order_by().values('question_id').annotate(
        n=Count('id'), right=Count('id', filter=Q(is_correct=True)),
    ).filter(n__gte=3).annotate(share=F('right') * 100.0 / F('n')).filter(share__lt=60).order_by(
        'share', '-n', 'question_id')[:WEAK_QUESTIONS])
    questions = Question.objects.select_related('quiz').in_bulk([row['question_id'] for row in rows])
    result, names = [], names_in_course(data.ids)
    for row in rows:
        question = questions[row['question_id']]
        result.append({
            'question_id': str(question.id), 'text': question.text[:300],
            'quiz_id': str(question.quiz_id), 'quiz_title': names[question.quiz_id],
            'answers_count': row['n'], 'correct_rate': round(float(row['share']), 1),
        })
    return result


def _recent(items, period: _Period, moment) -> list:
    """Davrdagi elementlar, yangisi birinchi (ko'pi bilan `LIST_LIMIT`)."""
    return [item for item in reversed(items) if period.has(moment(item))][:LIST_LIMIT]


def course_detail(teacher: User, course_id, range_key: str = '30d', now=None) -> dict:
    """`GET /analytics/teacher/courses/<id>/` — guruh ichi: har o'quvchi, darslar, vazifalar, testlar va qiyin savollar."""
    course = Course.objects.filter(pk=course_id, teacher=teacher).first()
    if course is None:
        raise NotFound(_('Guruh topilmadi.'))
    period = _Period(range_key, now)
    data = _Data([course], period)
    totals = _measure(data.rows, period.has)
    students = [_student_row(row, period) for row in data.rows]
    _rank(students)
    students.sort(key=lambda s: (s['rank'] is None, s['rank'] or 0, s['name'].lower()))

    by_source = defaultdict(list)
    for row in data.rows:
        for _at, value, kind, source_id in row.scores:
            by_source[kind, source_id].append(value)
    waiting = defaultdict(int)
    for (assignment_id, _student), sub in data.latest_submissions.items():
        waiting[assignment_id] += sub['status'] == Submission.Status.PENDING_REVIEW

    lessons = []
    for lesson in _recent([x for x in data.lessons if x.status == Lesson.Status.FINISHED], period, lambda x: x.starts_at):
        came, expected = data.lesson_totals[lesson.id]
        lessons.append({
            'id': str(lesson.id), 'title': lesson.title or course.title, 'starts_at': lesson.starts_at,
            'attended': came, 'expected': expected, 'attendance_rate': _rate(came, expected),
        })
    assignments = []
    for item in _recent(data.assignments, period, lambda x: x.moment):
        done, expected = data.assignment_totals[item.id]
        assignments.append({
            'id': str(item.id), 'title': item.title, 'due_at': item.due_at, 'submitted': done, 'expected': expected,
            'completion': _rate(done, expected), 'score': _mean(by_source['homework', item.id]), 'pending_reviews': waiting[item.id],
        })
    quizzes, names = [], names_in_course(data.ids)
    for quiz in _recent(data.quizzes, period, lambda x: x.moment):
        taken, expected = data.quiz_totals[quiz.id]
        quizzes.append({
            'id': str(quiz.id), 'title': names[quiz.id], 'due_at': quiz.due_at, 'taken': taken, 'expected': expected,
            'completion': _rate(taken, expected), 'score': _mean(by_source['quiz', quiz.id]),
        })
    return {
        **_head(period),
        'course': {'id': str(course.id), 'title': course.title, 'subject': course.subject, 'kind': course.kind},
        'totals': {
            'students_count': len(students), **totals, **_lesson_counts(data),
            **_rating_fields(*_ratings(data).get(course.id, (None, 0))),
            'pending_reviews': _pending(data).get(course.id, 0), 'avg_review_hours': _mean(data.review_hours),
            'attention_count': sum(s['attention'] != 'ok' for s in students),
        },
        'deltas': _deltas(data.rows, period, totals),
        'trends': _trends(data.rows, period),
        'grade_distribution': _grades(data.rows, period),
        'students': students,
        'lessons': lessons, 'assignments': assignments, 'quizzes': quizzes,
        'weak_questions': _weak_questions(data),
    }


def student_detail(teacher: User, student_id, range_key: str = '30d', course_id=None, now=None) -> dict:
    """`GET /analytics/teacher/students/<id>/` — bitta o'quvchi, faqat SHU o'qituvchining guruhlari bo'yicha."""
    courses = Course.objects.filter(
        teacher=teacher, enrollments__student_id=student_id, enrollments__status=Enrollment.Status.APPROVED,
        enrollments__student__is_active=True,
    )
    courses = list((courses.filter(pk=course_id) if course_id else courses.filter(is_active=True)).order_by('title'))
    if not courses:
        raise NotFound(_("O'quvchi topilmadi."))
    period = _Period(range_key, now)
    data = _Data(courses, period)
    mine = [row for row in data.rows if row.student.id == student_id]
    totals = _measure(mine, period.has)

    groups = []
    for course in courses:
        peers = [_student_row(row, period) for row in data.by_course[course.id]]
        _rank(peers)
        own = next(s for s in peers if s['id'] == str(student_id))
        average = _measure(data.by_course[course.id], period.has)
        groups.append({
            'course_id': str(course.id), 'course_title': course.title,
            **{key: value for key, value in own.items() if key not in ('id', 'name', 'username', 'avatar')},
            'students_count': len(peers), 'joined_at': data.by_key[course.id, student_id].enrollment.member_since,
            'group_average': {key: average[key] for key in MAIN_KEYS},
        })

    titles, names = {course.id: course.title for course in courses}, names_in_course(data.ids)
    exits = dict(FocusEvent.objects.filter(
        student_id=student_id, kind=FocusEvent.Kind.EXIT, lesson_id__in=list(data.lesson_totals),
    ).order_by().values('lesson_id').annotate(n=Count('id')).values_list('lesson_id', 'n'))
    lessons = sorted((x for row in mine for x in row.lessons), key=lambda x: x[0])
    homework = sorted((x for row in mine for x in row.homework), key=lambda x: x[0])
    quizzes = sorted((x for row in mine for x in row.quizzes), key=lambda x: x[0])
    scores = {(kind, source_id): round(value, 1) for row in mine for _at, value, kind, source_id in row.scores}

    def submission_status(item) -> str:
        sub = data.latest_submissions.get((item.id, student_id))
        return sub['status'] if sub else 'missing'

    return {
        **_head(period),
        'student': _person(mine[0].student),
        'totals': {**totals, 'focus_exits': sum(exits.get(x[2].id, 0) for x in lessons if period.has(x[0]))},
        'deltas': _deltas(mine, period, totals),
        'trends': _trends(mine, period),
        'grade_distribution': _grades(mine, period),
        'groups': groups,
        'lessons': [{
            'id': str(lesson.id), 'course_title': titles[lesson.course_id], 'title': lesson.title or titles[lesson.course_id],
            'starts_at': lesson.starts_at, 'attended': present, 'focus_exits': exits.get(lesson.id, 0),
        } for _at, present, lesson in _recent(lessons, period, lambda x: x[0])],
        'assignments': [{
            'id': str(item.id), 'course_title': titles[item.course_id], 'title': item.title, 'due_at': item.due_at,
            'status': submission_status(item), 'on_time': on_time, 'score': scores.get(('homework', item.id)),
        } for _at, _sent, on_time, item in _recent(homework, period, lambda x: x[0])],
        'quizzes': [{
            'id': str(quiz.id), 'course_title': titles[quiz.course_id], 'title': names[quiz.id], 'due_at': quiz.due_at,
            'taken': done, 'score': scores.get(('quiz', quiz.id)),
        } for _at, done, quiz in _recent(quizzes, period, lambda x: x[0])],
    }
