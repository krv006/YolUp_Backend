"""Mobil QA (2026-12-24) topgan uch narsa: so'ralmagan diqqat tekshiruvi sanalardi, darsning haqiqiy boshlanishi va
yozuvning to'liq emasligi mijozga aytilmasdi."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User

from .models import Attendance, AttentionCheck, Course, Enrollment, Lesson, LessonRecording


class AppFieldTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='af_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user(username='af_s', password='x', role=User.Role.STUDENT)
        course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        now = timezone.now()
        self.began = now - timedelta(minutes=10)
        self.lesson = Lesson.objects.create(
            course=course, starts_at=now - timedelta(minutes=25), status=Lesson.Status.LIVE,
            live_started_at=self.began, first_live_at=self.began)
        self.attendance = Attendance.objects.create(lesson=self.lesson, student=self.student, joined_at=self.began)
        self.client.force_authenticate(self.teacher)

    def checks(self, *minutes_from_now):
        for offset in minutes_from_now:
            AttentionCheck.objects.create(
                lesson=self.lesson, student=self.student, due_at=timezone.now() + timedelta(minutes=offset))

    def row(self):
        response = self.client.get('/api/v1/attendance/', {'lesson': str(self.lesson.id)})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['results'][0]

    def test_a_check_not_asked_yet_is_not_counted(self):
        self.checks(-5, -2, 8)
        self.assertEqual(self.row()['attention_total'], 2)

    def test_the_single_row_agrees_with_the_list(self):
        self.checks(-5, -2, 8)
        response = self.client.patch(
            f'/api/v1/attendance/{self.attendance.id}/', {'teacher_note': 'faol'}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['attention_total'], 2)

    def test_finishing_the_lesson_drops_the_checks_never_asked(self):
        self.checks(-5, 8)
        response = self.client.post(f'/api/v1/lessons/{self.lesson.id}/finish/', {}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(AttentionCheck.objects.filter(lesson=self.lesson).count(), 1)

    def test_the_lesson_tells_when_it_really_began(self):
        response = self.client.get(f'/api/v1/lessons/{self.lesson.id}/')
        self.assertIn('began_at', response.json())
        self.assertEqual(response.json()['began_at'][:19], timezone.localtime(self.began).isoformat()[:19])

    def test_a_scheduled_lesson_has_not_begun(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(
            status=Lesson.Status.SCHEDULED, live_started_at=None, first_live_at=None)
        self.assertIsNone(self.client.get(f'/api/v1/lessons/{self.lesson.id}/').json()['began_at'])

    def recording(self, **fields):
        LessonRecording.objects.create(lesson=self.lesson, status=LessonRecording.Status.RECORDING, **fields)
        response = self.client.get(f'/api/v1/lessons/{self.lesson.id}/recording/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_a_recording_with_lost_chunks_says_so(self):
        body = self.recording(audio_sessions=[{'session': 'a', 'offset': 0, 'missing': 4}])
        self.assertTrue(body['incomplete'])

    def test_a_recording_with_every_chunk_is_complete(self):
        body = self.recording(audio_sessions=[{'session': 'a', 'offset': 0}])
        self.assertFalse(body['incomplete'])
