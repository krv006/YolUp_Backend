""""N kishi darsda": o'qituvchi faqat haqiqatan xonada bo'lsa sanaladi."""
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.lessons.models import Course, Lesson

from . import services


class PresenceHostTests(TestCase):
    def setUp(self):
        cache.clear()
        self.teacher = User.objects.create_user('pr_t', password='x', role=User.Role.TEACHER)
        course = Course.objects.create(title='Algebra', subject='math', teacher=self.teacher)
        self.lesson = Lesson.objects.create(
            course=course, title='Dars', starts_at=timezone.now() - timedelta(minutes=5), duration_min=45,
            status=Lesson.Status.LIVE,
        )

    def count(self, identities=None, error=None):
        cache.clear()
        with mock.patch.object(services, '_room_identities', return_value=identities, side_effect=error):
            return services.lesson_presence(user=self.teacher, lesson_id=str(self.lesson.id))['count']

    def test_teacher_who_left_the_room_is_not_counted(self):
        self.assertEqual(self.count(identities=set()), 0)

    def test_teacher_in_the_room_is_counted(self):
        self.assertEqual(self.count(identities={f'user-{self.teacher.id}'}), 1)

    def test_livekit_failure_keeps_the_old_answer(self):
        self.assertEqual(self.count(error=OSError('down')), 1)

    def test_livekit_is_asked_once_in_a_short_while(self):
        with mock.patch.object(services, '_room_identities', return_value=set()) as ask:
            for _ in range(3):
                services.lesson_presence(user=self.teacher, lesson_id=str(self.lesson.id))
        ask.assert_called_once()
