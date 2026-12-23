"""O'qituvchi jonli darsga qayta kirganda dars "qaytadan boshlangan" hisoblanmaydi (2026-12-22).

Qayta kirish `live_started_at` ni yangilaydi (osilib qolgan darsni yopish hisobi uchun), kechikish, kelmaganlik va davomat esa
darsning birinchi boshlangan paytidan (`first_live_at`) hisoblanadi."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import ParentChildLink, User
from apps.analytics import child
from apps.lessons import selectors, services
from apps.lessons.models import AttentionCheck, Course, Enrollment, Lesson
from apps.live import services as live_services
from apps.notifications.models import Notification


class TeacherReentryTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.teacher = User.objects.create_user(username='re_t', password='x', role='teacher', is_approved=True)
        self.student = User.objects.create_user(username='re_s', password='x', role='student', first_name='Ali')
        self.parent = User.objects.create_user(username='re_p', password='x', role='parent')
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status='approved')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        self.lesson = Lesson.objects.create(  # 30 daqiqa oldin boshlangan, o'qituvchi 1 daqiqa oldin qayta kirgan
            course=self.course, starts_at=self.now - timedelta(minutes=30), duration_min=60, status='live',
            first_live_at=self.now - timedelta(minutes=30), live_started_at=self.now - timedelta(minutes=1))

    def enroll(self, minutes_ago, student=None):
        return Enrollment.objects.create(
            course=self.course, student=student or self.student, status='approved', joined_at=self.now - timedelta(minutes=minutes_ago))

    def kinds(self):
        return list(Notification.objects.filter(kind__startswith='attendance.').values_list('kind', flat=True))

    def test_a_student_coming_after_the_reentry_is_still_late(self):
        self.enroll(600)
        with self.captureOnCommitCallbacks(execute=True):
            services.mark_joined(lesson=self.lesson, student=self.student)
        self.assertEqual(self.kinds(), ['attendance.late'])
        self.assertEqual(Notification.objects.get(kind='attendance.late').data['late_minutes'], 30)

    def test_absence_alert_is_not_postponed(self):
        self.enroll(600)
        self.assertEqual(services.send_absence_alerts(now=self.now), 1)

    def test_a_student_accepted_during_the_lesson_is_not_reported_absent(self):
        self.enroll(10)
        self.assertEqual(services.send_absence_alerts(now=self.now), 0)
        self.assertEqual(self.kinds(), [])

    def test_every_attendance_count_uses_the_first_start(self):
        """Dars o'rtasida qabul qilinib, darsga kirmagan o'quvchi bu darsning davomatiga kirmaydi, o'qituvchi keyin qayta kirsa ham."""
        self.enroll(10)
        Lesson.objects.filter(pk=self.lesson.pk).update(status='finished')
        row = selectors.with_enrolled_at_lesson(Lesson.objects.filter(pk=self.lesson.pk), 'n').get()
        self.assertEqual(row.n, 0)
        self.assertEqual(child.finished_lessons_for(self.student, self.now - timedelta(days=1), self.now + timedelta(days=1)).count(), 0)

    def test_the_attention_schedule_stays_the_same_for_everyone(self):
        other = User.objects.create_user(username='re_s2', password='x', role='student')
        self.enroll(600), self.enroll(600, other)
        Lesson.objects.filter(pk=self.lesson.pk).update(live_started_at=self.lesson.first_live_at)
        live_services._ensure_attention_schedule(lesson=Lesson.objects.get(pk=self.lesson.pk), student=self.student)
        Lesson.objects.filter(pk=self.lesson.pk).update(live_started_at=self.now)
        live_services._ensure_attention_schedule(lesson=Lesson.objects.get(pk=self.lesson.pk), student=other)
        due = {s.pk: list(AttentionCheck.objects.filter(student=s).order_by('due_at').values_list('due_at', flat=True)) for s in (self.student, other)}
        self.assertTrue(due[other.pk])
        self.assertEqual(due[self.student.pk], due[other.pk])

    def test_old_lessons_without_the_first_start_still_work(self):
        self.enroll(600)
        Lesson.objects.filter(pk=self.lesson.pk).update(first_live_at=None, live_started_at=self.now - timedelta(minutes=20))
        self.assertEqual(Lesson.objects.get(pk=self.lesson.pk).began_at, self.now - timedelta(minutes=20))
        self.assertEqual(services.send_absence_alerts(now=self.now), 1)
        Lesson.objects.filter(pk=self.lesson.pk).update(live_started_at=None)
        self.assertEqual(Lesson.objects.get(pk=self.lesson.pk).began_at, self.lesson.starts_at)
