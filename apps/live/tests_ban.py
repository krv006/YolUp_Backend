"""Chetlashtirish: o'quvchi xonadan chiqarilmagan bo'lsa o'qituvchi buni biladi."""
from types import SimpleNamespace
from unittest.mock import patch

from django.utils import timezone
from livekit.api import ServerError, ServerErrorCode
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Lesson, LessonBan


class BanRemovalTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='bn_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user(username='bn_s', password='x', role=User.Role.STUDENT)
        course = Course.objects.create(teacher=self.teacher, title='Algebra')
        self.lesson = Lesson.objects.create(course=course, starts_at=timezone.now(), status=Lesson.Status.LIVE)
        self.client.force_authenticate(self.teacher)

    def ban(self, error=None):
        def run(coroutine):
            coroutine.close()
            if error:
                raise error

        # Faqat `services` ichidagi nom almashtiriladi: umumiy `asyncio.run` ni asgiref ham ishlatadi (doska ulanishini yopish)
        with patch('apps.live.services.asyncio', SimpleNamespace(run=run)):
            response = self.client.post('/api/v1/live/ban/', {
                'lesson_id': str(self.lesson.id), 'student_id': str(self.student.id),
            }, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(LessonBan.objects.filter(lesson=self.lesson, student=self.student).exists())
        return response.data['removed']

    def test_removed_or_not_connected_counts_as_removed(self):
        self.assertTrue(self.ban())
        self.assertTrue(self.ban(ServerError(ServerErrorCode.NOT_FOUND, 'participant not found', status=404)))

    def test_an_unreachable_media_server_is_reported(self):
        with self.assertLogs('apps', 'WARNING'):
            self.assertFalse(self.ban(ConnectionError('livekit down')))
