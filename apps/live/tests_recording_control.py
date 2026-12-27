"""Dars yozuvini o'qituvchi boshqaradi: kirishda "ha / keyinroq", keyin sozlamalardan (2026-12-28). Hamma qurilmada bir xil."""
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import ParentChildLink, User
from apps.lessons import services as lesson_services
from apps.lessons.models import Enrollment, Lesson, LessonRecording
from apps.live import egress
from apps.live.tests_egress import EgressTestBase


class RecordingControlBase(EgressTestBase):
    def setUp(self):
        super().setUp()
        self.student = User.objects.create_user(username='rc_s', password='x', role=User.Role.STUDENT)
        self.parent = User.objects.create_user(username='rc_p', password='x', role=User.Role.PARENT)
        self.stranger = User.objects.create_user(username='rc_t2', password='x', role=User.Role.TEACHER, is_approved=True)
        self.admin = User.objects.create_user(username='rc_a', password='x', role=User.Role.ADMIN)
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        self.url = f'/api/v1/lessons/{self.lesson.id}/recording-control/'
        self.client = self.login(self.teacher)
        sleeper = mock.patch.object(egress.time, 'sleep')
        sleeper.start()
        self.addCleanup(sleeper.stop)

    def login(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def choose(self, enabled, client=None):
        with self.captureOnCommitCallbacks(execute=True):
            return (client or self.client).patch(self.url, {'enabled': enabled}, format='json')

    def enter(self, **body):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post('/api/v1/live/token/', {'lesson_id': str(self.lesson.id), **body}, format='json')

    def finish(self):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(f'/api/v1/lessons/{self.lesson.id}/finish/', {}, format='json')


class ChoiceTests(RecordingControlBase):
    def test_nothing_is_recorded_until_the_teacher_answers(self):
        data = self.enter(recording_prompt=True).json()
        self.assertEqual(data['recording'], {'enabled': None, 'decided': False, 'active': False, 'server_recording': True})
        egress.sync()
        self.assertEqual(self.lk.started, [])

    def test_yes_starts_the_server_recording(self):
        self.enter(recording_prompt=True)
        self.assertEqual(self.choose(True).status_code, 200)
        self.assertEqual(len(self.lk.started), 1)
        self.assertEqual(self.client.get(self.url).json(),
                         {'enabled': True, 'decided': True, 'active': True, 'server_recording': True})
        lesson = self.client.get(f'/api/v1/lessons/{self.lesson.id}/').json()
        self.assertTrue(lesson['recording_active'])
        self.assertIsNotNone(lesson['recording_started_at'])

    def test_later_means_no_recording_and_no_second_question(self):
        self.enter(recording_prompt=True)
        self.choose(False)
        egress.sync()
        self.assertEqual(self.lk.started, [])
        self.assertTrue(self.enter(recording_prompt=True).json()['recording']['decided'])

    def test_later_can_be_turned_on_from_settings(self):
        self.enter(recording_prompt=True)
        self.choose(False)
        self.choose(True)
        self.assertEqual(len(self.lk.started), 1)

    def test_old_apps_that_do_not_ask_are_recorded_as_before(self):
        self.assertIsNone(self.enter().json()['recording']['enabled'])
        self.assertEqual(len(self.lk.started), 1)
        # keyin yangi mijoz kirdi: ketayotgan yozuv to'xtamaydi
        self.assertTrue(self.enter(recording_prompt=True).json()['recording']['enabled'])
        self.assertEqual(self.lk.stopped, [])

    def test_choice_made_before_the_lesson_starts_is_kept(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.SCHEDULED)
        self.choose(False)
        self.assertTrue(self.enter(recording_prompt=True).json()['recording']['decided'])
        self.assertEqual(self.lk.started, [])


class StopAndResumeTests(RecordingControlBase):
    def setUp(self):
        super().setUp()
        self.choose(True)

    def test_stop_then_resume_makes_a_second_part_of_the_same_recording(self):
        self.choose(False)
        self.assertEqual(self.lk.stopped, ['EG_1'])
        self.assertFalse(self.client.get(self.url).json()['active'])
        self.assertFalse(self.client.get(f'/api/v1/lessons/{self.lesson.id}/').json()['recording_active'])
        self.assertEqual(egress.sync()['started'], 0)
        self.choose(True)
        recording = LessonRecording.objects.get(lesson=self.lesson)
        self.assertEqual([part['id'] for part in recording.egress_files], ['EG_1', 'EG_2'])
        self.assertTrue(self.client.get(self.url).json()['active'])

    def test_repeated_yes_does_not_open_a_second_recording(self):
        self.choose(True)
        cache.clear()
        self.choose(True)
        self.assertEqual(len(self.lk.started), 1)

    def test_a_failed_stop_is_retried_by_the_scheduler(self):
        with mock.patch.object(egress, '_client', side_effect=RuntimeError('aloqa yo\'q')):
            self.choose(False)
        self.assertTrue(self.client.get(self.url).json()['active'])  # hali yozilyapti — yashirmaymiz
        self.assertEqual(egress.sync()['stopped'], 1)
        self.assertEqual(self.lk.stopped, ['EG_1'])
        self.assertFalse(self.client.get(self.url).json()['active'])

    def test_a_stopped_recording_is_still_finalized_after_the_lesson(self):
        self.choose(False)
        self._write_part(LessonRecording.objects.get(lesson=self.lesson).egress_files[0]['file'])
        self.finish()
        with mock.patch.object(lesson_services, 'publish_recording_message'):
            self.assertEqual(egress.sync()['finalized'], 1)
        self.assertEqual(LessonRecording.objects.get(lesson=self.lesson).status, LessonRecording.Status.COMPLETED)

    def test_teacher_says_no_while_the_recording_is_starting(self):
        self.choose(False)
        real, seen = egress.wanted, []

        def wanted(lesson):  # birinchi tekshiruvda hali "ha" edi, yozuv ochilgach esa bazada allaqachon "yo'q"
            seen.append(lesson.record_mode)
            return True if len(seen) == 1 else real(lesson)

        with mock.patch.object(egress, 'wanted', side_effect=wanted):
            self.assertFalse(egress.ensure_started(self.lesson.id))
        self.assertEqual(len(self.lk.started), 2)
        self.assertEqual((self.lk.stopped, self.lk.active), (['EG_1', 'EG_2'], []))
        self.assertFalse(self.client.get(self.url).json()['active'])


class FinishWithoutRecordingTests(RecordingControlBase):
    def test_unrecorded_lesson_does_not_get_a_failed_recording(self):
        self.choose(False)
        self.assertEqual(self.finish().status_code, 200)
        self.assertFalse(LessonRecording.objects.filter(lesson=self.lesson).exists())
        self.assertEqual(self.client.get(f'/api/v1/lessons/{self.lesson.id}/recording/').status_code, 404)

    def test_finished_and_cancelled_lessons_cannot_be_changed(self):
        for status in ('finished', 'cancelled'):
            Lesson.objects.filter(pk=self.lesson.pk).update(status=status)
            self.assertEqual(self.choose(True).status_code, 400)
        self.assertEqual(self.lk.started, [])


class AccessAndInputTests(RecordingControlBase):
    def test_only_the_lesson_teacher(self):
        for user in (self.student, self.parent, self.stranger, self.admin):
            client = self.login(user)
            self.assertIn(self.choose(True, client).status_code, (403, 404), user.role)
            self.assertIn(client.get(self.url).status_code, (403, 404), user.role)
        self.assertEqual(self.lk.started, [])

    def test_students_do_not_get_the_control_state(self):
        client = self.login(self.student)
        data = client.post('/api/v1/live/token/', {'lesson_id': str(self.lesson.id), 'recording_prompt': True}, format='json').json()
        self.assertIsNone(data['recording'])
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.record_mode, '')

    def test_odd_values(self):
        for value in (None, 'true', 1, [], {}):
            self.assertEqual(self.choose(value).status_code, 400, value)
        self.assertEqual(self.client.patch(self.url, [], format='json').status_code, 400)
        for value in ('true', 1, [], {}):
            self.assertEqual(self.enter(recording_prompt=value).status_code, 400, value)

    def test_without_server_recording_the_client_is_told(self):
        with override_settings(RECORDING_EGRESS=False):
            data = self.choose(True).json()
        self.assertEqual((data['enabled'], data['active'], data['server_recording']), (True, False, False))

    def test_everyone_in_the_lesson_hears_about_it(self):
        with mock.patch('apps.board.realtime._send') as send:
            self.choose(True)
            self.choose(False)
        events = [c.args[1] for c in send.call_args_list if c.args[1]['type'] == 'recording_state']
        self.assertIn({'type': 'recording_state', 'enabled': True, 'active': True}, events)
        self.assertEqual(events[-1], {'type': 'recording_state', 'enabled': False, 'active': False})
