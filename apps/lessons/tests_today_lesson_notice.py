"""Bugunga bitta dars qo'shilganda o'qituvchi tanlasa o'quvchilarga bildirishnoma (2026-12-06)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment
from apps.notifications.models import NotificationRecipient


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('x')
    user.save()
    return user


class TodayLessonNoticeTests(APITestCase):
    def setUp(self):
        self.teacher = make('tl_t', User.Role.TEACHER)
        self.s1, self.s2, self.pending = make('tl_s1', User.Role.STUDENT), make('tl_s2', User.Role.STUDENT), make('tl_p', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        for s in (self.s1, self.s2):
            Enrollment.objects.create(course=self.course, student=s, status=Enrollment.Status.APPROVED)
        Enrollment.objects.create(course=self.course, student=self.pending, status=Enrollment.Status.PENDING)
        self.client = APIClient()
        self.client.force_authenticate(self.teacher)

    def today_at(self, minutes_from_now=30):
        when = timezone.localtime() + timedelta(minutes=minutes_from_now)
        if when.date() != timezone.localdate():  # yarim tunga yaqin bo'lsa ham bugun qolsin
            when = timezone.localtime().replace(hour=23, minute=59, second=0, microsecond=0)
        return when

    def create(self, starts_at, **extra):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post('/api/v1/lessons/', {
                'course': str(self.course.id), 'title': 'Kasrlar', 'starts_at': starts_at.isoformat(), 'duration_min': 45, **extra,
            }, format='json')

    def notices(self):
        return list(NotificationRecipient.objects.filter(notification__kind='lesson.scheduled_today')
                    .values_list('user__username', 'notification__description').order_by('user__username'))

    def test_today_lesson_with_flag_notifies_approved_students(self):
        starts = self.today_at()
        r = self.create(starts, notify_students=True)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['students_notified'], 2)
        text = f"Bugun {starts.strftime('%H:%M')} da «Kasrlar» darsi bo'ladi."
        self.assertEqual(self.notices(), [('tl_s1', text), ('tl_s2', text)])

    def test_without_flag_nothing_is_sent(self):
        r = self.create(self.today_at(), notify_students=False)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotIn('students_notified', r.json())
        self.create(self.today_at())
        self.assertEqual(self.notices(), [])

    def test_not_today_or_series_is_not_notified(self):
        r = self.create(timezone.localtime() + timedelta(days=2), notify_students=True)
        self.assertEqual((r.status_code, r.json()['students_notified']), (201, 0))
        self.create(self.today_at(), notify_students=True, recurrence={'weekdays': [0], 'weeks': 2})
        self.assertEqual(self.notices(), [])
