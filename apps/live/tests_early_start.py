"""Sanasi kelmagan darsni oldindan boshlab bo'lmaydi; birinchi boshlanishdan keyin mutlaq chegara (2026-12-18)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.lessons import services as lesson_services
from apps.lessons.models import Course, Lesson


def make(username, role):
    user = User(username=username, role=role)
    user.set_password('StrongPass123!')
    user.save()
    return user


class EarlyStartTests(APITestCase):
    def setUp(self):
        self.teacher = make('t1', User.Role.TEACHER)
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        self.now = timezone.now()

    def token(self, lesson):
        client = APIClient()
        client.force_authenticate(self.teacher)
        return client.post('/api/v1/live/token/', {'lesson_id': str(lesson.pk)})

    def lesson(self, **extra):
        return Lesson.objects.create(course=self.course, duration_min=45, status=Lesson.Status.SCHEDULED, **extra)

    def test_future_lesson_cannot_be_started(self):
        lesson = self.lesson(starts_at=self.now + timedelta(days=3))
        self.assertEqual(self.token(lesson).status_code, 400)
        lesson.refresh_from_db()
        self.assertEqual(lesson.status, Lesson.Status.SCHEDULED)

    def test_lesson_can_be_started_within_30_minutes_before(self):
        lesson = self.lesson(starts_at=self.now + timedelta(minutes=20))
        self.assertEqual(self.token(lesson).status_code, 200)
        lesson.refresh_from_db()
        self.assertEqual(lesson.status, Lesson.Status.LIVE)
        self.assertIsNotNone(lesson.first_live_at)

    def test_rejoin_does_not_extend_past_hard_cap(self):
        lesson = self.lesson(starts_at=self.now - timedelta(minutes=10))
        self.assertEqual(self.token(lesson).status_code, 200)
        Lesson.objects.filter(pk=lesson.pk).update(
            first_live_at=self.now - timedelta(hours=5), live_started_at=self.now - timedelta(minutes=10),
        )  # qayta kirish `live_started_at`ni yangilagan
        self.assertEqual(lesson_services.auto_finish_expired_lessons(now=self.now), 1)
        lesson.refresh_from_db()
        self.assertEqual(lesson.status, Lesson.Status.FINISHED)
