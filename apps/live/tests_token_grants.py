"""LiveKit tokeni: o'qituvchiga mikrofon/kamera/ekran ruxsati ANIQ yoziladi, o'quvchi yopiq boshlanadi."""
from datetime import timedelta

import jwt
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment, Lesson


class TokenGrantTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='tg_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user(username='tg_s', password='x', role=User.Role.STUDENT)
        course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(
            course=course, title='Dars', starts_at=timezone.now() + timedelta(minutes=5), status=Lesson.Status.SCHEDULED,
        )

    def claims(self, user):
        if user.role == User.Role.STUDENT:
            # o'quvchi faqat o'qituvchi darsni boshlagandan keyin kira oladi
            self.lesson.status = Lesson.Status.LIVE
            self.lesson.save(update_fields=['status'])
        client = APIClient()
        client.force_authenticate(user)
        response = client.post('/api/v1/live/token/', {'lesson_id': str(self.lesson.id)})
        self.assertEqual(response.status_code, 200, response.content)
        return jwt.decode(response.json()['token'], options={'verify_signature': False})['video']

    def test_teacher_token_lists_all_publish_sources(self):
        video = self.claims(self.teacher)
        self.assertTrue(video['canPublish'])
        self.assertEqual(
            sorted(video['canPublishSources']), ['camera', 'microphone', 'screen_share', 'screen_share_audio'],
        )

    def join(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client.post('/api/v1/live/token/', {'lesson_id': str(self.lesson.id)}).json()

    def test_student_joins_with_the_camera_only(self):
        video = self.claims(self.student)  # 2026-12-20: kamera darhol, mikrofon va ekran — ruxsat bilan
        self.assertTrue(video['canPublish'])
        self.assertEqual(video['canPublishSources'], ['camera'])
        self.assertIs(self.join(self.student)['camera_on_join'], True)
        self.assertIs(self.join(self.teacher)['camera_on_join'], False)

    def test_camera_stays_off_when_closed_by_the_teacher_or_the_parent(self):
        from apps.accounts.models import Consent

        Lesson.objects.filter(pk=self.lesson.pk).update(status='live', open_camera=False)
        self.lesson.refresh_from_db()
        self.assertIs(self.join(self.student)['camera_on_join'], False)
        video = self.claims(self.student)
        self.assertFalse(video.get('canPublish', False))
        self.assertEqual(video.get('canPublishSources', []), [])
        Lesson.objects.filter(pk=self.lesson.pk).update(open_camera=True)
        Consent.objects.create(student=self.student, granted_by=self.teacher, kind=Consent.Kind.CAMERA, granted=False)
        self.assertIs(self.join(self.student)['camera_on_join'], False)
