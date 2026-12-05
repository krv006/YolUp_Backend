"""Xato jim yutilib, natija yo'qolib ketadigan holatlar bo'yicha regressiya testlari."""
import os
import tempfile
import threading
import time
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.db import transaction
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts import sessions
from apps.accounts.models import ParentChildLink, User, UserSession
from apps.chat import services as chat_services
from apps.core import audit
from apps.homework import ai_client
from apps.homework import services as homework_services
from apps.homework.models import Assignment
from apps.lessons import services as lesson_services
from apps.lessons.models import Course, Enrollment, Lesson
from apps.monitoring import services as monitoring_services
from apps.monitoring.management.commands import watchdog
from apps.notifications import services as notification_services
from apps.notifications.models import Notification
from apps.quizzes import llm


def make(username, role, **fields):
    return User.objects.create_user(username=username, password='StrongPass123!', role=role, **fields)


class AuditFailureTests(TransactionTestCase):
    def test_a_broken_audit_row_does_not_roll_back_the_action(self):
        teacher = make('sf_t', User.Role.TEACHER)
        with self.assertLogs('apps.audit', 'ERROR'), transaction.atomic():
            Course.objects.create(teacher=teacher, title='Saqlanishi kerak')
            audit.record(action='x', actor=teacher, meta={'bad': object()})
            self.assertTrue(Course.objects.exists())  # tranzaksiya hali ishlaydi
        self.assertTrue(Course.objects.filter(title='Saqlanishi kerak').exists())


class BroadcastFailureTests(TestCase):
    def test_push_and_email_go_out_when_the_socket_layer_is_down(self):
        sender, user = make('sf_a', User.Role.ADMIN), make('sf_u', User.Role.STUDENT)
        with patch('channels.layers.get_channel_layer', side_effect=ConnectionError('redis down')), \
                patch.object(notification_services, 'send_web_push') as web, \
                patch.object(notification_services, 'send_mobile_push') as mobile, \
                patch.object(notification_services, 'send_email_notification') as email, \
                self.assertLogs('apps', 'ERROR'), self.captureOnCommitCallbacks(execute=True):
            notification_services.send_notification(sender=sender, description='salom', target_type='user', user_id=user.id)
        self.assertEqual((web.call_count, mobile.call_count, email.call_count), (1, 1, 1))


class ChatBroadcastFailureTests(TestCase):
    def test_the_message_is_returned_and_push_is_scheduled_when_the_socket_layer_is_down(self):
        teacher, student = make('sf_ct', User.Role.TEACHER, is_approved=True), make('sf_cs', User.Role.STUDENT)
        course = Course.objects.create(teacher=teacher, title='Chat')
        Enrollment.objects.create(course=course, student=student, status=Enrollment.Status.APPROVED)
        room = chat_services.ensure_course_room(course)
        with patch('channels.layers.InMemoryChannelLayer.group_send', side_effect=ConnectionError('redis down')), \
                patch.object(chat_services.push, 'schedule') as push, \
                self.assertLogs('apps', 'ERROR'), self.captureOnCommitCallbacks(execute=True):
            message = chat_services.send_message(user=teacher, room_id=room.id, text='salom')
        push.assert_called_once_with(message)


class ReminderIsolationTests(TestCase):
    """Bitta oluvchidagi xato qolganlarning eslatmasini to'xtatmaydi."""

    def setUp(self):
        self.teacher = make('sf_rt', User.Role.TEACHER, is_approved=True)
        self.first, self.second = make('sf_r1', User.Role.STUDENT), make('sf_r2', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Eslatma')
        for student in (self.first, self.second):
            Enrollment.objects.create(course=self.course, student=student, status=Enrollment.Status.APPROVED)

    def failing_for(self, user):
        real = notification_services.send_notification

        def send(**kwargs):
            if kwargs['user_id'] == user.id:
                raise RuntimeError('boom')
            return real(**kwargs)

        return patch.object(notification_services, 'send_notification', side_effect=send)

    def test_lesson_reminders(self):
        Lesson.objects.create(course=self.course, starts_at=timezone.now() + timedelta(minutes=5))
        with self.failing_for(self.first), self.assertLogs('apps', 'ERROR'):
            self.assertEqual(lesson_services.send_lesson_reminders(), 2)  # o'qituvchi va ikkinchi o'quvchi
        self.assertEqual(lesson_services.send_lesson_reminders(), 1)  # faqat yetmagani qayta urinadi

    def test_deadline_reminders_are_not_repeated_to_those_who_got_them(self):
        assignment = Assignment.objects.create(course=self.course, title='V', due_at=timezone.now() + timedelta(minutes=30))
        Assignment.objects.filter(pk=assignment.pk).update(
            created_at=timezone.now() - timedelta(hours=1), reminder_parents_sent_at=timezone.now(),
        )
        with self.failing_for(self.first), self.assertLogs('apps', 'ERROR'):
            self.assertEqual(homework_services.send_deadline_reminders(), {'halfway': 1, '1h': 1, 'parents': 0})
        self.assertEqual(homework_services.send_deadline_reminders(), {'halfway': 0, '1h': 0, 'parents': 0})


class RevokedSessionTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = make('sf_s', User.Role.STUDENT)
        r = self.client.post('/api/v1/auth/login/', {'username': 'sf_s', 'password': 'StrongPass123!'}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        self.session = UserSession.objects.get(user=self.user)

    def me(self):
        return self.client.get('/api/v1/auth/me/').status_code

    def test_lost_cache_mark_is_recovered_from_the_database(self):
        with patch.object(sessions.cache, 'set', side_effect=ConnectionError), self.assertLogs('apps', 'ERROR'):
            sessions.revoke(self.session)
        self.assertEqual(self.me(), 401)

    def test_a_cached_active_answer_expires_quickly(self):
        self.assertEqual(self.me(), 200)
        with patch.object(sessions.cache, 'set', side_effect=ConnectionError), self.assertLogs('apps', 'ERROR'):
            sessions.revoke(self.session)
        self.assertLessEqual(sessions.ACTIVE_MARK_TTL, 60)
        cache.delete(sessions._mark_key(self.session.id))  # qisqa muddat tugadi
        self.assertEqual(self.me(), 401)

    def test_unreadable_cache_falls_back_to_the_database(self):
        UserSession.objects.filter(pk=self.session.pk).update(revoked_at=timezone.now())
        with patch.object(sessions.cache, 'get', side_effect=ConnectionError), self.assertLogs('apps', 'WARNING'):
            self.assertTrue(sessions.is_revoked(self.session.id))


class WatchdogDeliveryTests(SimpleTestCase):
    def setUp(self):
        env = patch.dict(os.environ, {
            'WATCHDOG_STATE_FILE': os.path.join(tempfile.mkdtemp(), 's.json'), 'WATCHDOG_FAIL_AFTER': '1',
            'ALERT_WEBHOOK_URL': 'http://hook',
        })
        env.start()
        self.addCleanup(env.stop)

    def run_once(self, up, delivered):
        with patch.object(watchdog, 'targets', return_value=[('M', 'https://x/', {})]), \
                patch.object(watchdog, 'check_url', return_value=(up, 'x')), \
                patch.object(watchdog, '_post', return_value=delivered) as post:
            call_command('watchdog', stdout=StringIO())
        return post.call_count

    def test_undelivered_down_and_recovery_alerts_are_sent_again(self):
        self.assertEqual(self.run_once(False, False), 1)
        self.assertEqual(self.run_once(False, True), 1)   # qayta urinish yetdi
        self.assertEqual(self.run_once(False, True), 0)   # endi takrorlanmaydi
        self.assertEqual(self.run_once(True, False), 1)
        self.assertEqual(self.run_once(True, True), 1)
        self.assertEqual(self.run_once(True, True), 0)


class DiskAlertTests(TestCase):
    def test_an_alert_that_reached_nobody_is_not_suppressed(self):
        cache.clear()
        make('sf_da', User.Role.ADMIN)
        with patch.object(monitoring_services, 'disk_percent', return_value=95.0):
            with patch.object(notification_services, 'send_notification', side_effect=RuntimeError('db')):
                call_command('check_disk', stdout=StringIO())
            call_command('check_disk', stdout=StringIO())
            call_command('check_disk', stdout=StringIO())
        self.assertEqual(Notification.objects.filter(kind='disk_alert').count(), 1)


class ParentDueReminderTests(TestCase):
    def test_only_the_unreached_parent_is_retried(self):
        teacher = make('sf_pt', User.Role.TEACHER)
        course = Course.objects.create(teacher=teacher, title='C')
        parents = []
        for i in (1, 2):
            student, parent = make(f'sf_st{i}', User.Role.STUDENT), make(f'sf_pa{i}', User.Role.PARENT)
            Enrollment.objects.create(course=course, student=student, status=Enrollment.Status.APPROVED)
            ParentChildLink.objects.create(parent=parent, student=student, status=ParentChildLink.Status.APPROVED)
            parents.append(parent)
        assignment = Assignment.objects.create(course=course, title='A', due_at=timezone.now() + timedelta(hours=20))
        real = notification_services.send_event

        def flaky(**kwargs):
            if parents[1] in kwargs['recipients']:
                raise RuntimeError('boom')
            return real(**kwargs)

        with patch.object(notification_services, 'send_event', side_effect=flaky):
            self.assertEqual(homework_services.send_deadline_reminders()['parents'], 1)
        assignment.refresh_from_db()
        self.assertIsNone(assignment.reminder_parents_sent_at)
        self.assertEqual(homework_services.send_deadline_reminders()['parents'], 1)
        assignment.refresh_from_db()
        self.assertIsNotNone(assignment.reminder_parents_sent_at)
        self.assertEqual(Notification.objects.filter(kind='homework_due_soon').count(), 2)


class CommandHelpTests(SimpleTestCase):
    def test_monitoring_commands_build_their_parsers(self):
        from django.core.management import load_command_class

        for name in ('check_disk', 'check_cpu_steal'):
            load_command_class('apps.monitoring', name).create_parser('manage.py', name).format_help()


class FinishLessonSideStepTests(TestCase):
    def test_a_failing_side_step_is_rolled_back_alone_and_the_lesson_still_finishes(self):
        teacher = make('sf_finish', User.Role.TEACHER)
        course = Course.objects.create(teacher=teacher, title='Algebra')
        lesson = Lesson.objects.create(course=course, starts_at=timezone.now(), status=Lesson.Status.LIVE)

        def broken(_lesson):
            Course.objects.create(teacher=teacher, title='yarim yozuv')
            raise RuntimeError('boom')

        with patch('apps.board.services.publish_board_pdf', side_effect=broken), self.assertLogs('apps', 'ERROR'):
            lesson_services.finish_lesson(teacher=teacher, lesson=lesson)
        self.assertFalse(Course.objects.filter(title='yarim yozuv').exists())
        lesson.refresh_from_db()
        self.assertEqual(lesson.status, Lesson.Status.FINISHED)


class _HtmlResponse:
    status_code = 200
    text = '<html>proxy error</html>'

    def json(self):
        raise ValueError('not json')


@override_settings(HOMEWORK_AI_URL='http://ai.test', OPENAI_API_KEY='sk-test')
class NonJsonAiReplyTests(SimpleTestCase):
    """200 bilan JSON bo'lmagan javob odatdagi xizmat xatosi bo'lsin: aks holda cron navbati shu yozuvda qulaydi."""

    def test_homework_service(self):
        with patch.object(ai_client.requests, 'get', return_value=_HtmlResponse()), \
                self.assertLogs(ai_client.logger, 'WARNING'), self.assertRaises(ai_client.AIServiceError):
            ai_client.fetch('abc')

    def test_language_model(self):
        with patch.object(llm.requests, 'post', return_value=_HtmlResponse()), patch.object(llm, '_check_budget'), \
                self.assertRaises(llm.LLMError):
            llm._post([{'role': 'user', 'content': 'x'}], 10)


class FirebaseStartRaceTests(SimpleTestCase):
    def test_two_threads_sending_the_first_push_do_not_switch_mobile_push_off(self):
        started = []

        def initialize_app(credential):
            if started:
                raise ValueError('The default Firebase app already exists.')
            time.sleep(0.05)  # ikkinchi oqim ham shu yerga yetib kelishi uchun
            if started:
                raise ValueError('The default Firebase app already exists.')
            started.append(True)
            return object()

        results = []
        with tempfile.NamedTemporaryFile(suffix='.json') as cred, \
                override_settings(GOOGLE_APPLICATION_CREDENTIALS=cred.name), \
                patch.object(notification_services, '_firebase_app', None), \
                patch.object(notification_services, '_firebase_unavailable', False), \
                patch('firebase_admin.credentials.Certificate'), \
                patch('firebase_admin.initialize_app', side_effect=initialize_app) as init:
            threads = [threading.Thread(target=lambda: results.append(notification_services._firebase_messaging()))
                       for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(init.call_count, 1)
        self.assertEqual(len(results), 2)
        self.assertNotIn(None, results)
