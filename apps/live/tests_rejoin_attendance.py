"""Darsga qayta kirgan o'quvchi davomatda "chiqib ketgan" bo'lib qolmaydi.

2026-12-24, mobil QA (production): o'quvchi 00:38 da chiqib 00:39 da qaytdi, dars 00:48 da tugadi — davomatda 22 daqiqa,
`left_at=00:38`. Ilova qayta kirishda `live/token/` so'ramaydi (token keshda), lekin darsda turib `client-health` yuboradi.
"""
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.lessons.models import Attendance, Course, Enrollment, Lesson, LessonBan


class RejoinAttendanceTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.teacher = User.objects.create_user(username='rj_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user(username='rj_s', password='x', role=User.Role.STUDENT)
        course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        now = timezone.now()
        self.lesson = Lesson.objects.create(
            course=course, starts_at=now - timedelta(minutes=30), status=Lesson.Status.LIVE,
            live_started_at=now - timedelta(minutes=30), first_live_at=now - timedelta(minutes=30))
        self.client.force_authenticate(self.student)

    def left(self, ago: timedelta) -> Attendance:
        now = timezone.now()
        return Attendance.objects.create(
            lesson=self.lesson, student=self.student, joined_at=now - timedelta(minutes=20), left_at=now - ago)

    def heartbeat(self):
        response = self.client.post(f'/api/v1/live/lesson/{self.lesson.id}/client-health/', {'tracks': []}, format='json')
        self.assertEqual(response.status_code, 201, response.content)

    def left_at(self, attendance):
        attendance.refresh_from_db()
        return attendance.left_at

    def test_a_new_token_clears_the_leave_time(self):
        attendance = self.left(timedelta(minutes=5))
        response = self.client.post('/api/v1/live/token/', {'lesson_id': str(self.lesson.id)}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIsNone(self.left_at(attendance))

    def test_a_heartbeat_from_the_room_clears_the_leave_time(self):
        attendance = self.left(timedelta(minutes=5))
        self.heartbeat()
        self.assertIsNone(self.left_at(attendance))

    def test_a_heartbeat_still_in_flight_after_leaving_changes_nothing(self):
        attendance = self.left(timedelta(seconds=2))
        self.heartbeat()
        self.assertIsNotNone(self.left_at(attendance))

    def test_a_finished_lesson_keeps_its_attendance(self):
        attendance = self.left(timedelta(minutes=5))
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.FINISHED)
        self.heartbeat()
        self.assertIsNotNone(self.left_at(attendance))

    def test_a_banned_student_is_not_brought_back(self):
        attendance = self.left(timedelta(minutes=5))
        LessonBan.objects.create(lesson=self.lesson, student=self.student, banned_by=self.teacher)
        self.heartbeat()
        self.assertIsNotNone(self.left_at(attendance))
