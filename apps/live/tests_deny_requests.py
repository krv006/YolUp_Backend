"""Mikrofon/kamera so'rovini rad etish: noma'lum o'quvchi uchun 500 emas, 404 (tarjima funksiyasi `_` soyalanib qolgan edi)."""
import uuid
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment, Lesson, MicRequest


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


class DenyRequestsTests(APITestCase):
    def setUp(self):
        self.teacher = make('dr_t', User.Role.TEACHER)
        self.student = make('dr_s', User.Role.STUDENT)
        course = Course.objects.create(teacher=self.teacher, title='Fizika')
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(
            course=course, starts_at=timezone.now(), duration_min=45, status=Lesson.Status.LIVE, live_started_at=timezone.now(),
        )
        self.client = APIClient()
        self.client.force_authenticate(self.teacher)

    def post(self, name, student_id):
        return self.client.post(f'/api/v1/live/{name}/', {'lesson_id': str(self.lesson.id), 'student_id': str(student_id)}, format='json')

    def test_unknown_student_is_404_not_500(self):
        for name in ('deny-mic', 'deny-camera'):
            self.assertEqual(self.post(name, uuid.uuid4()).status_code, 404, name)

    def test_deny_removes_the_pending_request(self):
        MicRequest.objects.create(lesson=self.lesson, student=self.student)
        r = self.post('deny-mic', self.student.id)
        self.assertEqual((r.status_code, r.json()), (200, {'denied': True}))
        self.assertFalse(MicRequest.objects.exists())
