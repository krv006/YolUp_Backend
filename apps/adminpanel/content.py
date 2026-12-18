"""Admin panel: o'qituvchilar ro'yxati/statistikasi, dashboard, tizim, murojaatlar, shikoyatlar, e'lonlar, hisoblagichlar."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Max, Q, Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.models import User
from apps.chat import spam
from apps.chat.models import ChatRoom, SpamReport
from apps.core import audit
from apps.homework.models import Assignment
from apps.lessons.models import Attendance, Course, Enrollment, Lesson, LessonRating, LessonRecording
from apps.monitoring import client_health, selectors as monitoring
from apps.monitoring.models import ClientHealthReport
from apps.notifications.models import Notification, NotificationRecipient
from apps.notifications.services import send_notification, strip_html
from apps.support import realtime as support_realtime
from apps.quizzes.models import Quiz, QuizAttempt
from apps.support.models import SupportMessage, SupportTicket
from apps.support.views import attachment_dict

from . import services
from .models import ComplaintNumber, TeacherRejection
from .services import Conflict, avatar_url, day, full_name, iso, today

ADMIN_ROLES = (User.Role.ADMIN, User.Role.SUPER_ADMIN)
MONTHS_SHORT = ['Yan', 'Fev', 'Mar', 'Apr', 'May', 'Iyn', 'Iyl', 'Avg', 'Sen', 'Okt', 'Noy', 'Dek']
MONTHS_FULL = ['Yanvar', 'Fevral', 'Mart', 'Aprel', 'May', 'Iyun', 'Iyul', 'Avgust', 'Sentabr', 'Oktabr', 'Noyabr', 'Dekabr']


def _rating(qs):
    agg = qs.aggregate(avg=Avg('stars'), n=Count('id'))
    return (round(agg['avg'], 1) if agg['avg'] is not None else None), agg['n']


# ── Sessiya ──────────────────────────────────────────────────────────────────

def current_admin(user: User) -> dict:
    return {'id': str(user.pk), 'name': full_name(user), 'avatarUrl': avatar_url(user),
            'role': 'Super admin' if user.role == User.Role.SUPER_ADMIN or user.is_superuser else 'Admin'}


# ── O'qituvchilar ────────────────────────────────────────────────────────────

def roster() -> dict:
    subs = services.ensure_all_subscriptions()
    metrics = services.teacher_metrics()
    ratings = {r['lesson__course__teacher_id']: r for r in LessonRating.objects.values('lesson__course__teacher_id').annotate(
        avg=Avg('stars'), n=Count('id'))}
    lessons = {r['course__teacher_id']: r['n'] for r in Lesson.objects.exclude(status=Lesson.Status.CANCELLED).values('course__teacher_id').annotate(
        n=Count('id'))}
    teachers = []
    for teacher in services.teachers_qs().order_by('-date_joined'):
        sub = subs.get(teacher.pk) or services.ensure_subscription(teacher)
        rating = ratings.get(teacher.pk)
        teachers.append({
            'id': str(teacher.pk), 'name': full_name(teacher), 'avatarUrl': avatar_url(teacher), 'username': teacher.username,
            'subject': teacher.subject or '', 'planId': sub.plan.key, 'courses': metrics[teacher.pk]['groups'], 'lessons': lessons.get(teacher.pk, 0),
            'ratingAvg': round(rating['avg'], 1) if rating else None, 'ratingCount': rating['n'] if rating else 0,
            'testCreation': bool(teacher.can_create_tests),
        })
    applicants = [{'id': str(t.pk), 'name': full_name(t), 'avatarUrl': avatar_url(t), 'username': t.username, 'subject': t.subject or '',
                   'appliedAt': iso(t.date_joined)}
                  for t in services.teachers_qs(approved=False).order_by('-date_joined')]
    return {'applicants': applicants, 'teachers': teachers}


def teacher_stats(user_id) -> dict:
    """`user_id` tasdiqlanmagan arizachiniki ham bo'lishi mumkin: raqamlar 0 / null."""
    try:
        teacher = User.objects.get(pk=user_id, role=User.Role.TEACHER)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'qituvchi topilmadi."))
    ratings = LessonRating.objects.filter(lesson__course__teacher=teacher)
    avg, count = _rating(ratings)
    dist = [ratings.filter(stars=s).count() for s in (5, 4, 3, 2, 1)]
    lessons = Lesson.objects.filter(course__teacher=teacher)
    done = lessons.filter(status=Lesson.Status.FINISHED).count()
    cancelled = lessons.filter(status=Lesson.Status.CANCELLED).count()
    scheduled = lessons.filter(status__in=(Lesson.Status.SCHEDULED, Lesson.Status.LIVE)).count()
    comments = [{'author': full_name(r.student), 'rating': r.stars, 'text': r.description}
                for r in ratings.exclude(description='').select_related('student').order_by('-created_at')[:30]]
    return {
        'id': str(teacher.pk), 'name': full_name(teacher), 'avatarUrl': avatar_url(teacher), 'username': teacher.username,
        'ratingAvg': avg, 'ratingCount': count,
        'distribution': dist, 'activeCourses': Course.objects.filter(teacher=teacher).count(),
        'students': Enrollment.objects.filter(course__teacher=teacher, status=Enrollment.Status.APPROVED).values('student_id').distinct().count(),
        'lessonsDone': done, 'lessonsScheduled': scheduled, 'lessonsCancelled': cancelled,
        'reliability': round(done / (done + cancelled) * 100, 1) if done + cancelled else None, 'comments': comments,
        'attendanceRate': _attendance_rate(teacher), 'homeworkSubmitRate': _homework_submit_rate(teacher),
        'testsCreated': Quiz.objects.filter(author=teacher).exclude(status=Quiz.Status.DRAFT).count(),
    }


def _approved_students_by_course(teacher: User) -> dict:
    return {r['course_id']: r['n'] for r in Enrollment.objects.filter(course__teacher=teacher, status=Enrollment.Status.APPROVED).values(
        'course_id').annotate(n=Count('student_id', distinct=True))}


def _attendance_rate(teacher: User):
    """O'quvchilarning o'rtacha davomati (%): darsga kirganlar / (tugagan darslar x guruhdagi o'quvchilar). Dars yo'q bo'lsa `None`."""
    from apps.lessons.selectors import with_enrolled_at_lesson

    lessons = Lesson.objects.filter(course__teacher=teacher, status=Lesson.Status.FINISHED)
    possible = with_enrolled_at_lesson(lessons, 'enrolled_now').aggregate(total=Sum('enrolled_now'))['total'] or 0  # dars paytidagi tarkib
    if not possible:
        return None
    attended = Attendance.objects.filter(lesson__in=lessons, joined_at__isnull=False).count()
    return round(min(attended / possible, 1) * 100, 1)


def _homework_submit_rate(teacher: User):
    """Topshirilgan uy vazifalari ulushi (%): faol vazifalar bo'yicha topshirgan o'quvchilar / vazifa berilgan o'quvchilar."""
    enrolled = _approved_students_by_course(teacher)
    assignments = Assignment.objects.filter(course__teacher=teacher, status=Assignment.Status.ACTIVE).annotate(
        assigned=Count('assigned_students', distinct=True), done=Count('submissions__student', distinct=True))
    expected = submitted = 0
    for item in assignments:
        target = item.assigned or enrolled.get(item.course_id, 0)  # alohida o'quvchilarga berilgan bo'lsa — shular, aks holda butun guruh
        expected += target
        submitted += min(item.done, target)
    return round(submitted / expected * 100, 1) if expected else None


def approve_applicant(*, admin: User, applicant_id, request=None) -> dict:
    teacher = services.get_teacher(applicant_id)
    from apps.accounts import services as account_services

    with transaction.atomic():
        if TeacherRejection.objects.filter(teacher=teacher).delete()[0] and not teacher.is_active:  # rad etilgan edi: akkaunt tiklanadi
            teacher.is_active = True
            teacher.save(update_fields=['is_active'])
        account_services.approve_teacher(admin=admin, teacher_id=teacher.pk, request=request)
        services.ensure_subscription(teacher, trial_from=today())  # tasdiqlangan kundan demo sinov
    return {'name': full_name(teacher), 'username': teacher.username}


def reject_applicant(*, admin: User, applicant_id, reason, request=None) -> None:
    """Arizani rad etadi: akkaunt faolsizlantiriladi (kira olmaydi, ro'yxatdan chiqadi), sabab saqlanadi. Tasdiqlangan o'qituvchiga 409."""
    if reason is not None and not isinstance(reason, str):
        raise ValidationError({'reason': _("Matn bo'lishi kerak.")})
    reason = (reason or '').strip()
    if len(reason) > 500:
        raise ValidationError({'reason': _("Ko'pi bilan 500 belgi.")})
    teacher = services.get_teacher(applicant_id)
    if teacher.is_approved:
        raise Conflict(_("Bu o'qituvchi allaqachon tasdiqlangan."))
    if TeacherRejection.objects.filter(teacher=teacher).exists():
        raise Conflict(_('Bu ariza allaqachon rad etilgan.'))
    with transaction.atomic():
        TeacherRejection.objects.create(teacher=teacher, reason=reason, rejected_by=admin)
        teacher.is_active = False
        teacher.save(update_fields=['is_active'])
        audit.record(action='teacher.reject', actor=admin, target=teacher, meta={'reason': reason} if reason else None, request=request)


def set_test_creation(*, teacher_id, enabled) -> dict:
    if not isinstance(enabled, bool):
        raise ValidationError({'enabled': _("true yoki false bo'lishi kerak.")})
    teacher = services.get_teacher(teacher_id)
    teacher.can_create_tests = enabled
    teacher.save(update_fields=['can_create_tests'])
    return {'name': full_name(teacher), 'enabled': enabled}


def send_payment_reminder(*, admin: User, teacher_id) -> None:
    teacher = services.get_teacher(teacher_id)
    sub = services.ensure_subscription(teacher)
    until = f' ({day(sub.paid_until)})' if sub.paid_until else ''
    send_notification(
        sender=admin, description=f"Obuna to'lovini eslatamiz: {sub.plan.name} tarifi{until}. Savol bo'lsa support bilan bog'laning.",
        target_type=Notification.Target.USER, user_id=teacher.pk, kind='payment_reminder',
    )


# ── Dashboard ────────────────────────────────────────────────────────────────

def dashboard_summary() -> dict:
    now = today()
    month_start = datetime.combine(now.replace(day=1), time.min)
    month_start = timezone.make_aware(month_start)
    teachers = list(services.teachers_qs())
    avg, count = _rating(LessonRating.objects.all())
    done_by_course = {r['course_id']: r for r in Lesson.objects.filter(status=Lesson.Status.FINISHED).values('course_id').annotate(n=Count('id'))}
    attended = {r['lesson__course_id']: r['n'] for r in Attendance.objects.filter(joined_at__isnull=False).values('lesson__course_id').annotate(
        n=Count('id'))}
    enrolled = {r['course_id']: r['n'] for r in Enrollment.objects.filter(status=Enrollment.Status.APPROVED).values('course_id').annotate(n=Count('id'))}
    course_ratings = {r['lesson__course_id']: r for r in LessonRating.objects.values('lesson__course_id').annotate(avg=Avg('stars'))}
    top_courses = []
    for course in Course.objects.select_related('teacher').annotate(n=Count('enrollments', filter=Q(enrollments__status='approved'))).order_by('-n')[:5]:
        lessons_done = (done_by_course.get(course.pk) or {}).get('n', 0)
        possible = lessons_done * enrolled.get(course.pk, 0)
        top_courses.append({
            'id': str(course.pk), 'title': course.title, 'teacherName': full_name(course.teacher), 'studentCount': course.n,
            'avgRating': round(course_ratings[course.pk]['avg'], 1) if course.pk in course_ratings else None,
            'attendanceRate': round(attended.get(course.pk, 0) / possible * 100, 1) if possible else None,
        })
    this_month = {r['course__teacher_id']: r['n'] for r in Lesson.objects.filter(
        status=Lesson.Status.FINISHED, starts_at__gte=month_start).values('course__teacher_id').annotate(n=Count('id'))}
    metrics = services.teacher_metrics()
    teacher_ratings = {r['lesson__course__teacher_id']: r['avg'] for r in LessonRating.objects.values('lesson__course__teacher_id').annotate(
        avg=Avg('stars'))}
    cancelled = {r['course__teacher_id']: r['n'] for r in Lesson.objects.filter(status=Lesson.Status.CANCELLED).values('course__teacher_id').annotate(
        n=Count('id'))}
    top_teachers = []
    for teacher in sorted(teachers, key=lambda t: (-this_month.get(t.pk, 0), -metrics[t.pk]['lessons']))[:5]:
        done, canc = metrics[teacher.pk]['lessons'], cancelled.get(teacher.pk, 0)
        top_teachers.append({
            'id': str(teacher.pk), 'name': full_name(teacher), 'avatarUrl': avatar_url(teacher), 'courseCount': metrics[teacher.pk]['groups'],
            'lessonsThisMonth': this_month.get(teacher.pk, 0),
            'avgRating': round(teacher_ratings[teacher.pk], 1) if teacher.pk in teacher_ratings else None,
            'reliability': round(done / (done + canc) * 100, 1) if done + canc else None,
        })
    return {
        'activeStudents': Enrollment.objects.filter(status=Enrollment.Status.APPROVED).values('student_id').distinct().count(),
        'newStudentsThisMonth': User.objects.filter(role=User.Role.STUDENT, date_joined__gte=month_start).count(),
        'activeTeachers': len(teachers), 'activeCourses': Course.objects.count(), 'avgRating': avg, 'ratingCount': count,
        'topCourses': top_courses, 'topTeachers': top_teachers,
    }


def _buckets(period: str) -> list:
    """[(boshlanish, tugash(kirmaydi), qisqa nom, to'liq nom)] — eskisi birinchi."""
    now = today()
    out = []
    if period == 'day':
        for i in range(13, -1, -1):
            d = now - timedelta(days=i)
            out.append((d, d + timedelta(days=1), f'{d.day} {MONTHS_SHORT[d.month - 1]}', f'{d.day} {MONTHS_FULL[d.month - 1]} {d.year}'))
    elif period == 'week':
        monday = now - timedelta(days=now.weekday())
        for i in range(7, -1, -1):
            s = monday - timedelta(weeks=i)
            e = s + timedelta(days=7)
            out.append((s, e, f'{s.day} {MONTHS_SHORT[s.month - 1]}', f'{s:%d.%m} – {(e - timedelta(days=1)):%d.%m.%Y}'))
    elif period == 'month':
        for i in range(11, -1, -1):
            index = now.year * 12 + now.month - 1 - i
            y, m = index // 12, index % 12 + 1
            s = date(y, m, 1)
            e = date(y + (m == 12), m % 12 + 1, 1)
            out.append((s, e, MONTHS_SHORT[m - 1], f'{MONTHS_FULL[m - 1]} {y}'))
    else:
        for i in range(2, -1, -1):
            y = now.year - i
            out.append((date(y, 1, 1), date(y + 1, 1, 1), str(y), str(y)))
    return out


def dashboard_trends(period: str) -> dict:
    if period not in ('day', 'week', 'month', 'year'):
        raise ValidationError({'period': _("day, week, month yoki year.")})
    buckets = _buckets(period)
    first, last = buckets[0][0], buckets[-1][1]
    tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(first, time.min), tz)
    end_dt = timezone.make_aware(datetime.combine(last, time.min), tz)

    def index_of(dt):
        d = timezone.localtime(dt).date()
        for i, (s, e, *_rest) in enumerate(buckets):
            if s <= d < e:
                return i
        return None

    n = len(buckets)
    enroll, done, cancelled = [0] * n, [0] * n, [0] * n
    for created in Enrollment.objects.filter(status=Enrollment.Status.APPROVED, created_at__gte=start_dt, created_at__lt=end_dt).values_list('created_at', flat=True):
        if (i := index_of(created)) is not None:
            enroll[i] += 1
    enrolled = {r['course_id']: r['n'] for r in Enrollment.objects.filter(status=Enrollment.Status.APPROVED).values('course_id').annotate(n=Count('id'))}
    attended_by_lesson = {r['lesson_id']: r['n'] for r in Attendance.objects.filter(
        joined_at__isnull=False, lesson__starts_at__gte=start_dt, lesson__starts_at__lt=end_dt).values('lesson_id').annotate(n=Count('id'))}
    attended, possible = [0] * n, [0] * n
    for lid, course_id, status, starts in Lesson.objects.filter(starts_at__gte=start_dt, starts_at__lt=end_dt).values_list(
            'id', 'course_id', 'status', 'starts_at'):
        i = index_of(starts)
        if i is None:
            continue
        if status == Lesson.Status.FINISHED:
            done[i] += 1
            attended[i] += attended_by_lesson.get(lid, 0)
            possible[i] += enrolled.get(course_id, 0)
        elif status == Lesson.Status.CANCELLED:
            cancelled[i] += 1
    scores = [[] for _i in range(n)]
    for created, score, max_score in QuizAttempt.objects.filter(created_at__gte=start_dt, created_at__lt=end_dt, max_score__gt=0).values_list(
            'created_at', 'score', 'max_score'):
        if (i := index_of(created)) is not None:
            scores[i].append(score / max_score * 100)
    return {
        'period': period, 'labels': [b[2] for b in buckets], 'fullLabels': [b[3] for b in buckets], 'enrollments': enroll,
        'lessonsCompleted': done, 'lessonsCancelled': cancelled,
        'quizAvgScore': [round(sum(v) / len(v), 1) if v else None for v in scores],
        'attendanceRate': [round(attended[i] / possible[i] * 100, 1) if possible[i] else None for i in range(n)],
    }


# ── Tizim ────────────────────────────────────────────────────────────────────

def _sample_dict(sample):
    return None if sample is None else {
        'cpuPercent': sample.cpu_percent, 'memoryPercent': sample.memory_percent, 'memoryUsedMb': sample.memory_used_mb,
        'memoryTotalMb': sample.memory_total_mb, 'createdAt': iso(sample.created_at),
    }


def system_health() -> dict:
    recent = list(monitoring.history(hours=1))
    gaps = [(b.created_at - a.created_at).total_seconds() for a, b in zip(recent, recent[1:])]
    interval = max(1, round(sum(gaps) / len(gaps) / 60)) if gaps else 1
    recordings = LessonRecording.objects.filter(status=LessonRecording.Status.COMPLETED)
    teachers = [{'teacherId': str(r['lesson__course__teacher_id']), 'teacherName': full_name(User.objects.get(pk=r['lesson__course__teacher_id'])),
                 'videoCount': r['n'], 'sizeGb': 0.0}  # Yozuv fayllari MEDIA serverda; hajmi APP bazasida saqlanmaydi (hujjatga qarang)
                for r in recordings.values('lesson__course__teacher_id').annotate(n=Count('id')).order_by('-n')]
    return {'server': {'current': _sample_dict(monitoring.latest_sample(None)), 'sampleIntervalMinutes': interval,
                       'activeConnections': _active_connections()},
            'videos': {'totalVideos': recordings.count(), 'teachers': teachers}}


def _active_connections() -> int:
    """Hozir jonli darsda ulangan foydalanuvchilar: mijoz har ~30 soniyada salomatlik hisoboti yuboradi, so'nggi 2 daqiqada yuborganlar."""
    since = timezone.now() - timedelta(minutes=2)
    return ClientHealthReport.objects.filter(created_at__gte=since).values('user_id').distinct().count()


def _uptime_percent(samples: list, hours: int):
    """Server ishlagan vaqt ulushi (%): monitoring namunalari soni / shu oraliqda kutilgan soni. Namuna yetarli bo'lmasa `None`."""
    if len(samples) < 2:
        return None
    gaps = sorted((b.created_at - a.created_at).total_seconds() for a, b in zip(samples, samples[1:]))
    interval = gaps[len(gaps) // 2]
    if interval <= 0:
        return None
    window = min(hours * 3600, (timezone.now() - samples[0].created_at).total_seconds())
    expected = max(1.0, window / interval)
    return round(min(100.0, len(samples) / expected * 100), 2)


def server_history(hours) -> dict:
    hours = hours if hours in (6, 24, 72, 168) else 24
    samples = list(monitoring.history(hours=hours))
    peak = monitoring.peak_sample(hours=hours)
    return {'hours': hours, 'points': len(samples),
            'avgCpuPercent': round(sum(s.cpu_percent for s in samples) / len(samples), 1) if samples else 0,
            'peak': {'cpuPercent': peak.cpu_percent, 'createdAt': iso(peak.created_at)} if peak else None,
            'uptimePercent': _uptime_percent(samples, hours)}


def _recording_size_mb(recording: LessonRecording):
    """Fayl shu serverda bo'lsa hajmi (MB); yozuvlar MEDIA serverda tursa `None` (APP server ko'rmaydi)."""
    root = getattr(settings, 'RECORDINGS_DIR', None)
    if not root:
        return None
    for name in (recording.mp4_file_name, recording.file_name):
        if name:
            try:
                return round((Path(root) / Path(name).name).stat().st_size / 1048576, 1)
            except OSError:
                continue
    return None


def recordings(limit) -> list:
    """Tayyor dars yozuvlari (yangisi birinchi). `sizeMb`/`quality` ma'lum bo'lmasa `null`."""
    limit = limit if isinstance(limit, int) and 1 <= limit <= 100 else 20
    rows = LessonRecording.objects.filter(status=LessonRecording.Status.COMPLETED).select_related('lesson__course__teacher').order_by('-created_at')[:limit]
    out = []
    for r in rows:
        lesson, course = r.lesson, r.lesson.course
        label = lesson.title or r.title
        out.append({
            'id': str(r.pk), 'lessonTitle': f'{course.title} — {label}' if label else course.title, 'teacherName': full_name(course.teacher),
            'durationMinutes': lesson.duration_min, 'sizeMb': _recording_size_mb(r), 'quality': None, 'recordedAt': iso(r.ended_at or r.created_at),
        })
    return out


def _browser_os(ua: str) -> tuple:
    ua = ua or ''
    browser = next((name for key, name in (('Edg/', 'Edge'), ('OPR/', 'Opera'), ('Chrome/', 'Chrome'), ('Firefox/', 'Firefox'), ('Safari/', 'Safari'))
                    if key in ua), '')
    os_name = next((name for key, name in (('Windows', 'Windows'), ('Android', 'Android'), ('iPhone', 'iOS'), ('iPad', 'iOS'), ('Mac OS', 'macOS'),
                                           ('Linux', 'Linux')) if key in ua), '')
    return browser, os_name


def _client_extras(user_ids: list, hours: int) -> dict:
    """Foydalanuvchi bo'yicha hisobotlardan: o'rtacha RTT (ms), kamera o'lchami, mikrofon holati (eng so'nggi hisobotdan).
    Paket yo'qotish FOIZI hisoblanmaydi: mijoz faqat yo'qolgan paketlar sonini yuboradi, jami paketlar soni yo'q."""
    if not user_ids:
        return {}
    since = timezone.now() - timedelta(hours=hours)
    rows = ClientHealthReport.objects.filter(user_id__in=user_ids, created_at__gte=since).order_by('-created_at').values_list('user_id', 'tracks')[:5000]
    rtt, found = defaultdict(list), defaultdict(dict)
    for user_id, tracks in rows:
        key = str(user_id)
        for track in tracks or []:
            if isinstance(track.get('rtt'), (int, float)):
                rtt[key].append(track['rtt'])
            if track.get('source') == 'camera' and 'resolution' not in found[key] and track.get('width') and track.get('height'):
                height = int(track['height'])
                found[key]['resolution'] = f'{height}p HD' if height >= 720 else f'{height}p'
            if track.get('source') == 'microphone' and 'mic' not in found[key]:
                found[key]['mic'] = (track.get('bitrate') or 0) > 0
    for key, values in rtt.items():
        found[key]['latency'] = round(sum(values) / len(values))
    return dict(found)


def client_health_summary(hours) -> dict:
    hours = hours if hours in (24, 72, 168, 336) else 24
    data = client_health.summary(hours=hours, limit=1)
    names = {str(u.pk): full_name(u) for u in User.objects.filter(pk__in=[row['user_id'] for row in data['users']])}
    extras = _client_extras([row['user_id'] for row in data['users']], hours)
    users = []
    for row in data['users']:
        browser, os_name = _browser_os(row['user_agent'])
        extra = extras.get(row['user_id'], {})
        users.append({
            'userId': row['user_id'], 'username': row['username'], 'fullName': names.get(row['user_id'], row['username']), 'role': row['role'] or 'student',
            'reports': row['reports'], 'cpuLimitedReports': row['cpu_limited_reports'], 'bandwidthLimitedReports': row['bandwidth_limited_reports'],
            'minFps': row['min_fps'], 'minFpsContext': None, 'lastAt': iso(row['last_at']), 'cores': row['hardware_concurrency'],
            'memoryGb': row['device_memory_gb'], 'browser': browser, 'os': os_name,
            'avgLatencyMs': extra.get('latency'), 'packetLossPercent': None, 'videoResolution': extra.get('resolution'),
            'micActive': extra.get('mic'),
        })
    return {'hours': hours, 'reportIntervalSeconds': int(getattr(settings, 'CLIENT_HEALTH_REPORT_SECONDS', 30)), 'total': data['total'],
            'cpuLimitedTotal': data['cpu_limited_total'], 'users': users}


# ── Murojaatlar ──────────────────────────────────────────────────────────────

def _ticket_dict(ticket: SupportTicket) -> dict:
    messages = list(ticket.messages.all())
    last = messages[-1] if messages else None
    return {
        'id': str(ticket.pk), 'number': ticket.number, 'subject': ticket.subject, 'preview': (last.body if last else '')[:120].replace('\n', ' '),
        'status': ticket.status,
        'requester': {'name': full_name(ticket.user), 'avatarUrl': avatar_url(ticket.user), 'username': ticket.user.username,
                      'role': ticket.user.role if ticket.user.role in ('student', 'teacher', 'parent') else 'student'},
        'createdAt': iso(ticket.created_at), 'closedAt': day(timezone.localtime(ticket.updated_at).date()) if ticket.status == 'closed' else None,
        'messages': [{'id': str(m.pk), 'from': 'support' if m.from_staff else 'user', 'text': m.body, 'sentAt': iso(m.created_at),
                      'attachments': [{**attachment_dict(a), 'url': services.absolute_url(attachment_dict(a)['url'])} for a in m.attachments.all()]}
                     for m in messages],
    }


def _tickets():
    return SupportTicket.objects.select_related('user').prefetch_related('messages__attachments')


def tickets() -> list:
    return [_ticket_dict(t) for t in _tickets().order_by('-updated_at')[:500]]


def _get_ticket(pk) -> SupportTicket:
    try:
        return _tickets().get(pk=pk)
    except (SupportTicket.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Murojaat topilmadi.'))


@transaction.atomic
def reply_ticket(*, admin: User, pk, text, files=None) -> dict:
    """Murojaatga javob. Matn yoki fayl (PNG/JPG/PDF, ovozli xabar: webm/ogg/mp3/m4a/wav) bo'lishi kerak."""
    from apps.support.views import _notify, _save_attachments, _validate_attachments

    ticket = _get_ticket(pk)
    text = (text or '').strip() if isinstance(text, str) else ''
    validated = _validate_attachments(files or [], allow_voice=True)
    if not text and not validated:
        raise ValidationError({'text': _("Bo'sh bo'lmasin.")})
    if ticket.status == SupportTicket.Status.CLOSED:
        raise Conflict(_('Yopilgan murojaatga javob yuborib bo‘lmaydi.'))
    message = SupportMessage.objects.create(ticket=ticket, author=admin, body=text[:5000], from_staff=True)
    _save_attachments(message, validated)
    ticket.status = SupportTicket.Status.ANSWERED
    ticket.save(update_fields=['status', 'updated_at'])
    _notify(sender=admin, recipients=[ticket.user], text=(text or _('Fayl biriktirildi'))[:200], ticket=ticket, kind='support_reply',
            title=_('Murojaat #%(n)s ga javob keldi') % {'n': ticket.number})
    support_realtime.broadcast_ticket(ticket, 'message')
    return _ticket_dict(_get_ticket(pk))


def close_ticket(*, pk) -> dict:
    ticket = _get_ticket(pk)
    ticket.status = SupportTicket.Status.CLOSED
    ticket.save(update_fields=['status', 'updated_at'])
    support_realtime.broadcast_ticket(ticket, 'closed')
    return _ticket_dict(_get_ticket(pk))


# ── Shikoyatlar ──────────────────────────────────────────────────────────────

_REPORT_STATUS = {'open': 'new', 'resolved': 'approved', 'dismissed': 'rejected'}
_REASON = {'harassment': 'harassment', 'insult': 'insult', 'advertising': 'spam', 'other': 'spam'}


def _chat_user(user: User) -> dict:
    return {'name': full_name(user), 'avatarUrl': avatar_url(user), 'username': user.username, 'role': user.role if user.role in ('student', 'teacher', 'parent') else 'student'}


def _evidence(report: SpamReport) -> list:
    rows = report.evidence
    if not rows:  # eski shikoyat (dalil saqlanmagan): hozirgi suhbatdan
        rows = spam.snapshot_messages(report.room, report.reporter_id)
    out = []
    for i, row in enumerate(rows, start=1):
        at = datetime.fromisoformat(row['at']) if row.get('at') else None
        out.append({'id': f'{report.pk}-{i}', 'author': 'accused' if row['author'] == 'reported' else 'reporter', 'text': row['text'],
                    'time': timezone.localtime(at).strftime('%H:%M') if at else ''})
    return out


def _ensure_complaint_numbers() -> None:
    """Raqami yo'q shikoyatlarga yaratilgan tartibda raqam beradi (1, 2, 3 ...). Parallel so'rov bo'lsa ikkinchisi jim o'tadi."""
    missing = list(SpamReport.objects.filter(number_row__isnull=True).order_by('created_at').values_list('pk', flat=True))
    if not missing:
        return
    try:
        with transaction.atomic():
            last = ComplaintNumber.objects.aggregate(m=Max('number'))['m'] or 0
            ComplaintNumber.objects.bulk_create([ComplaintNumber(report_id=pk, number=last + i) for i, pk in enumerate(missing, start=1)])
    except IntegrityError:
        pass


def _chat_info(room: ChatRoom) -> dict:
    """Shikoyat qaysi suhbatdan: shaxsiy yoki guruh (kurs) chati. Hozir shikoyat faqat shaxsiy chatdan keladi."""
    if room.kind == ChatRoom.Kind.DIRECT:
        return {'kind': 'private', 'title': None}
    return {'kind': 'group', 'title': room.course.title if room.course_id else None}


def _complaint_dict(report: SpamReport, number: int | None = None) -> dict:
    return {
        'id': str(report.pk), 'number': number, 'chat': _chat_info(report.room), 'status': _REPORT_STATUS[report.status], 'reason': _REASON.get(report.reason, 'spam'),
        'accused': _chat_user(report.reported), 'reporter': _chat_user(report.reporter), 'sentAt': iso(report.created_at),
        'resolvedAt': day(timezone.localtime(report.handled_at).date()) if report.handled_at else None, 'messages': _evidence(report),
    }


def _reports():
    return SpamReport.objects.select_related('reporter', 'reported', 'room__course', 'handled_by')


def _numbers(reports: list) -> dict:
    _ensure_complaint_numbers()
    return dict(ComplaintNumber.objects.filter(report_id__in=[r.pk for r in reports]).values_list('report_id', 'number'))


def complaints() -> list:
    reports = list(_reports().order_by('-created_at')[:500])
    numbers = _numbers(reports)
    return [_complaint_dict(r, numbers.get(r.pk)) for r in reports]


def decide_complaint(*, admin: User, pk, action: str, request=None) -> dict:
    try:
        report = _reports().get(pk=pk)
    except (SpamReport.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Shikoyat topilmadi.'))
    if report.status != SpamReport.Status.OPEN:
        raise Conflict(_('Bu shikoyat bo‘yicha qaror allaqachon qabul qilingan.'))
    spam.handle_report(admin=admin, report_id=pk, action='resolve' if action == 'approve' else 'dismiss', request=request)
    report = _reports().get(pk=pk)
    return _complaint_dict(report, _numbers([report]).get(report.pk))


# ── E'lonlar ─────────────────────────────────────────────────────────────────

KIND = 'admin_announcement'
MAX_SELECTED = 500  # `users` auditoriyasida bir martada tanlanadigan foydalanuvchilar
GROUP_KINDS = {'teachers': 'teacher', 'students': 'student'}  # butun rol bo'yicha (2026-12-06)


def _is_uuid(value) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def _recipient(user: User) -> dict:
    return {'id': str(user.pk), 'name': full_name(user), 'avatarUrl': avatar_url(user), 'username': user.username,
            'role': user.role if user.role in ('student', 'teacher') else 'student'}


def _announcement_dict(note: Notification) -> dict:
    recipients = list(note.recipients.select_related('user'))
    read = [r for r in recipients if r.read_at]
    single = note.target_type == Notification.Target.USER
    group = (note.data or {}).get('audience')
    if single and recipients:
        audience = {'kind': 'user', 'user': _recipient(recipients[0].user)}
    elif group == 'users':
        audience = {'kind': 'users', 'users': [_recipient(r.user) for r in recipients]}
    elif group in GROUP_KINDS:
        audience = {'kind': group}
    else:
        audience = {'kind': 'all'}
    return {
        'id': str(note.pk), 'title': (note.data or {}).get('title') or None,
        'audience': audience,
        'audienceSize': len(recipients), 'text': strip_html(note.description), 'sentAt': iso(note.created_at), 'readCount': len(read),
        'readAt': iso(read[0].read_at) if single and read else None,
    }


def _active_audience():
    return User.objects.filter(is_active=True).filter(Q(role=User.Role.STUDENT) | Q(role=User.Role.TEACHER, is_approved=True))


def announcements() -> dict:
    notes = Notification.objects.filter(kind=KIND).order_by('-created_at')[:200]
    return {'items': [_announcement_dict(n) for n in notes],
            'activeUsers': {'teachers': _active_audience().filter(role=User.Role.TEACHER).count(),
                            'students': _active_audience().filter(role=User.Role.STUDENT).count()}}


def announcement_readers(pk) -> dict:
    try:
        note = Notification.objects.get(pk=pk, kind=KIND)
    except (Notification.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("E'lon topilmadi."))
    rows = note.recipients.filter(read_at__isnull=False).select_related('user').order_by('read_at')
    return {'announcement': _announcement_dict(note), 'readers': [{'user': _recipient(r.user), 'readAt': iso(r.read_at)} for r in rows]}


def recipient_search(q: str, role: str = '') -> list:
    """`role`: `teacher` | `student` | `parent` | bo'sh (hammasi). Bir nechta foydalanuvchi tanlash uchun 20 tagacha natija.
    E'lon auditoriyasi — o'quvchilar va tasdiqlangan o'qituvchilar, shuning uchun `parent` bo'sh ro'yxat qaytaradi."""
    from apps.core.text import search_term

    q = search_term(q)
    if not q:
        return []
    qs = _active_audience().filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    if role in ('teacher', 'student', 'parent'):
        qs = qs.filter(role=role)
    return [_recipient(u) for u in qs.order_by('first_name', 'username')[:20]]


def send_announcement(*, admin: User, audience, text, title=None) -> dict:
    text = (text or '').strip() if isinstance(text, str) else ''
    if not text:
        raise ValidationError({'text': _("Bo'sh bo'lmasin.")})
    if title is not None and not isinstance(title, str):
        raise ValidationError({'title': _("Matn bo'lishi kerak.")})
    title = (title or '').strip()
    if len(title) > 120:
        raise ValidationError({'title': _("Ko'pi bilan 120 belgi.")})
    data = {'title': title} if title else None  # push va ilova ro'yxatida sarlavha shu (`announce_title`)
    kind = (audience or {}).get('kind') if isinstance(audience, dict) else None
    if kind == 'user':
        try:
            user = _active_audience().get(pk=audience.get('userId'))
        except (User.DoesNotExist, ValueError, TypeError):
            raise NotFound(_('Foydalanuvchi topilmadi.'))
        note = send_notification(sender=admin, description=text, target_type=Notification.Target.USER, user_id=user.pk, kind=KIND, data=data)
    elif kind == 'all':
        ids = list(_active_audience().exclude(pk=admin.pk).values_list('pk', flat=True))
        note = send_notification(sender=admin, description=text, target_type=Notification.Target.USERS, user_ids=ids, kind=KIND, data=data)
    elif kind == 'users':  # tanlangan bir nechta foydalanuvchi (2026-12-06)
        raw = audience.get('userIds')
        if not isinstance(raw, list) or not raw:
            raise ValidationError({'audience': _("Kamida bitta foydalanuvchini tanlang.")})
        if len(raw) > MAX_SELECTED:
            raise ValidationError({'audience': _("Bir martada ko'pi bilan %(n)s ta foydalanuvchi.") % {'n': MAX_SELECTED}})
        wanted = list(dict.fromkeys(str(v) for v in raw))  # takrorlanganlar bir marta
        valid = [v for v in wanted if _is_uuid(v)]
        found = {str(pk) for pk in _active_audience().filter(pk__in=valid).values_list('pk', flat=True)}
        missing = [v for v in wanted if v not in found]
        if missing:  # topilmagan, faol bo'lmagan yoki noto'g'ri id — qaysilari ekanligi bilan (panel shularni belgilaydi)
            raise ValidationError({'userIds': missing})
        ids = list(found)
        note = send_notification(sender=admin, description=text, target_type=Notification.Target.USERS, user_ids=ids, kind=KIND,
                                 data={**(data or {}), 'audience': 'users'})
    elif kind in GROUP_KINDS:  # barcha o'qituvchilar yoki barcha o'quvchilar
        ids = list(_active_audience().filter(role=GROUP_KINDS[kind]).exclude(pk=admin.pk).values_list('pk', flat=True))
        if not ids:
            raise ValidationError({'audience': _("Bu guruhda faol foydalanuvchi yo'q.")})
        note = send_notification(sender=admin, description=text, target_type=Notification.Target.USERS, user_ids=ids, kind=KIND,
                                 data={**(data or {}), 'audience': kind})
    else:
        raise ValidationError({'audience': _("all, teachers, students, users yoki user bo'lishi kerak.")})
    return _announcement_dict(note)


# ── Sidebar ──────────────────────────────────────────────────────────────────

def badges() -> dict:
    return {'pendingApplicants': services.teachers_qs(approved=False).count(),
            'openTickets': SupportTicket.objects.filter(status=SupportTicket.Status.OPEN).count(),
            'newComplaints': SpamReport.objects.filter(status=SpamReport.Status.OPEN).count()}
