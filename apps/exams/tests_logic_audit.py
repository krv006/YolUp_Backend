"""Imtihon mantig'i: vaqt o'zgarishi va o'chirish xabari, imtihondagi testning oldindan ko'rinmasligi (2026-12-22 tekshiruvi)."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from apps.accounts.models import User
from apps.lessons.models import ReminderPref
from apps.notifications.models import NotificationRecipient

from . import services
from .models import Exam, ExamAttempt
from .tests import ExamTestBase


class ExamNoticeTests(ExamTestBase):
    def setUp(self):
        super().setUp()
        self.student = User.objects.get(pk=self.child_id)
        self.exam = Exam.objects.get(pk=self.make_exam()['id'])
        self.pref = ReminderPref.objects.create(
            user=self.student, kind=ReminderPref.Kind.EXAM, target_id=self.exam.id, sent_at=timezone.now())

    def sent(self, kind):
        return NotificationRecipient.objects.filter(user=self.student, notification__kind=kind).count()

    def patch(self, body):
        self.auth(self.teacher_token)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.patch(f'/api/v1/exams/{self.exam.id}/', body, format='json')

    def test_moving_the_exam_tells_the_students_and_rearms_their_reminder(self):
        resp = self.patch({'starts_at': (timezone.now() + timedelta(days=3)).isoformat()})
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(self.sent('exam_rescheduled'), 1)
        self.pref.refresh_from_db()
        self.assertIsNone(self.pref.sent_at)

    def test_renaming_or_resending_the_same_time_is_silent(self):
        self.assertEqual(self.patch({'title': 'Yangi nom', 'starts_at': self.exam.starts_at.isoformat()}).status_code, 200)
        self.assertEqual(self.sent('exam_rescheduled'), 0)

    def test_starting_now_tells_the_students(self):
        self.assertEqual(self.patch({'start_now': True}).status_code, 200)
        self.assertEqual(self.sent('exam_rescheduled'), 1)

    def test_deleting_an_upcoming_exam_tells_the_students(self):
        self.auth(self.teacher_token)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(f'/api/v1/exams/{self.exam.id}/').status_code, 204)
        self.assertEqual(self.sent('exam_cancelled'), 1)
        self.assertFalse(ReminderPref.objects.filter(pk=self.pref.pk).exists())

    def test_a_failing_notice_does_not_break_creating_the_exam(self):
        with mock.patch('apps.notifications.services.send_notification', side_effect=RuntimeError('boom')):
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.patch({'title': 'X'}).status_code, 200)
                self.make_exam(title='Ikkinchi')


class ExamQuizSecrecyTests(ExamTestBase):
    """Imtihonga biriktirilgan test imtihon tugaguncha /quizzes/ orqali ochilmaydi (savollarni oldindan ko'rib bo'lmaydi)."""

    def status(self, token):
        self.auth(token)
        return self.client.get(f'/api/v1/quizzes/{self.qa}/').status_code

    def test_hidden_before_and_during_the_exam_and_open_after_it(self):
        exam = self.make_exam()
        self.assertEqual(self.status(self.child_token), 404)
        self.assertEqual(self.status(self.parent_token), 404)
        self.assertEqual(self.status(self.teacher_token), 200)
        self.assertEqual(self.submit(self.qa, []).status_code, 404)
        self.auth(self.child_token)
        self.assertNotIn(self.qa, str(self.client.get('/api/v1/quizzes/').json()))
        self.shift(exam['id'], 5)
        self.assertEqual(self.status(self.child_token), 404)
        self.assertEqual(self.current(exam['id']).status_code, 200)  # imtihonning o'zi ishlayveradi
        self.shift(exam['id'], 60)
        self.assertEqual(self.status(self.child_token), 200)
        self.assertEqual(self.status(self.parent_token), 200)


class ExamAttemptLockTests(ExamTestBase):
    def test_focus_events_from_a_stale_row_are_not_lost(self):
        exam = Exam.objects.get(pk=self.make_exam()['id'])
        self.shift(exam.id, 1)
        exam.refresh_from_db()
        student = User.objects.get(pk=self.child_id)
        ExamAttempt.objects.create(exam=exam, student=student)
        with mock.patch.object(type(ExamAttempt.objects), 'select_for_update', autospec=True,
                               side_effect=type(ExamAttempt.objects).select_for_update) as lock:
            services.record_focus(student=student, exam=exam, kind='blur')
            services.finish_attempt(student=student, exam=exam)
        self.assertEqual(lock.call_count, 2)
