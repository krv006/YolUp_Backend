"""Bir xil amal ikki marta (tugma qayta bosilgan, ikki qurilma, cron bilan bir payt): xabar, dars va akkaunt ikkilanmasin.

`Stale*` testlari eskirgan obyekt orqali poygani har bazada takrorlaydi; `Parallel*` testlari haqiqiy ikki ulanish bilan
ishlaydi va faqat PostgreSQL'da yuradi (sqlite qator qulflamaydi)."""
import shutil
import tempfile
import threading
import time
from datetime import date, time as clock, timedelta
from unittest import mock, skipUnless

from django.db import connection, connections
from django.db.models import QuerySet
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts import selectors as account_selectors
from apps.accounts import services as account_services
from apps.accounts.models import ParentChildLink, User
from apps.board.models import BoardSheet
from apps.chat.models import Message
from apps.notifications.models import Notification
from apps.quizzes import services as quiz_services
from apps.quizzes.models import Quiz

from . import services
from .models import Attendance, Course, Enrollment, Lesson

MEDIA = tempfile.mkdtemp(prefix='yolup-test-media-')


def switch_to_parent(teacher_pk):
    return account_services.switch_or_provision_role(
        current_user=User.objects.get(pk=teacher_pk), role='parent', request=RequestFactory().post('/'))


def people():
    teacher = User.objects.create_user('cc_t', password='x', role=User.Role.TEACHER, is_approved=True, phone='+998901112233')
    student = User.objects.create_user('cc_s', password='x', role=User.Role.STUDENT)
    course = Course.objects.create(teacher=teacher, title='K', subject='math')
    Enrollment.objects.create(course=course, student=student, status=Enrollment.Status.APPROVED)
    return teacher, student, course


@override_settings(MEDIA_ROOT=MEDIA)
class StaleObjectTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.teacher, self.student, self.course = people()
        self.lesson = Lesson.objects.create(
            course=self.course, starts_at=timezone.now(), status=Lesson.Status.LIVE, live_started_at=timezone.now(), room_name='r')

    def test_finishing_twice_announces_once(self):
        BoardSheet.objects.create(lesson=self.lesson, index=0, strokes=[{'id': 'a', 'points': [[1, 1], [9, 9]]}])
        stale = Lesson.objects.get(pk=self.lesson.pk)  # ikkinchi so'rov darsni hali `live` deb o'qib ulgurgan
        with mock.patch.object(services, '_notify_teacher_lesson_finished') as notify:
            services.finish_lesson(teacher=self.teacher, lesson=self.lesson)
            services.finish_lesson(teacher=self.teacher, lesson=stale)
        self.assertEqual(notify.call_count, 1)
        self.assertEqual(Message.objects.filter(system_key='board_ready').count(), 1)

    def test_a_cancelled_lesson_cannot_be_finished_with_a_stale_copy(self):
        lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now() + timedelta(days=1), room_name='r2')
        stale = Lesson.objects.get(pk=lesson.pk)
        services.cancel_lesson(teacher=self.teacher, lesson=lesson)
        with self.assertRaises(ValidationError):
            services.finish_lesson(teacher=self.teacher, lesson=stale)

    def test_the_parents_hear_about_one_join_once(self):
        parent = User.objects.create_user('cc_p', password='x', role=User.Role.PARENT)
        ParentChildLink.objects.create(parent=parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        stale = Attendance.objects.create(lesson=self.lesson, student=self.student)  # ikkinchi qurilma ko'rgan holat
        with mock.patch.object(services, 'notify_parents_attendance') as notify, self.captureOnCommitCallbacks(execute=True):
            services.mark_joined(lesson=self.lesson, student=self.student)
            with mock.patch.object(Attendance.objects, 'get_or_create', return_value=(stale, False)):
                services.mark_joined(lesson=self.lesson, student=self.student)
        self.assertEqual(notify.call_count, 1)

    def test_switching_role_twice_creates_one_account(self):
        first, second = User.objects.get(pk=self.teacher.pk), User.objects.get(pk=self.teacher.pk)
        request = RequestFactory().post('/')
        one = account_services.switch_or_provision_role(current_user=first, role='parent', request=request)
        two = account_services.switch_or_provision_role(current_user=second, role='parent', request=request)
        self.assertEqual(one.pk, two.pk)
        self.assertEqual(account_selectors.linked_accounts(first).filter(role='parent').count(), 1)


@skipUnless(connection.vendor == 'postgresql', 'qator qulflari faqat PostgreSQL\'da')
class ParallelRequestTests(TransactionTestCase):
    def setUp(self):
        self.teacher, self.student, self.course = people()

    def together(self, *calls):
        """Har chaqiruv o'z ulanishida, ikkinchisi birinchisi tugamasidan boshlanadi. Natijalar: qiymat yoki xato."""
        results = [None] * len(calls)

        def run(number, call):
            try:
                results[number] = call()
            except Exception as error:  # noqa: BLE001 — test xatoning o'zini tekshiradi
                results[number] = error
            finally:
                connections.close_all()

        threads = [threading.Thread(target=run, args=(number, call)) for number, call in enumerate(calls)]
        for thread in threads:
            thread.start()
            time.sleep(0.15)
        for thread in threads:
            thread.join(timeout=30)
        return results

    def slow(self, target, name):
        original = getattr(target, name)

        def wait_then_call(*args, **kwargs):
            time.sleep(0.6)
            return original(*args, **kwargs)

        return mock.patch.object(target, name, wait_then_call)

    def test_two_identical_schedules_make_one_series(self):
        start = date.today() + timedelta(days=7)

        def make():
            return services.schedule_recurring(
                teacher=self.teacher, course=self.course, days=[start.weekday()], start_time=clock(10, 0),
                end_time=clock(11, 0), weeks=2, start_date=start)

        with self.slow(Lesson.objects, 'bulk_create'):
            results = self.together(make, make)
        self.assertEqual(Lesson.objects.filter(course=self.course).count(), 2, results)
        self.assertEqual(sum(isinstance(r, ValidationError) for r in results), 1, results)

    def test_cancelling_one_series_from_two_lessons_neither_deadlocks_nor_notifies_twice(self):
        start = date.today() + timedelta(days=7)
        first, second = services.schedule_recurring(
            teacher=self.teacher, course=self.course, days=[start.weekday()], start_time=clock(10, 0),
            end_time=clock(11, 0), weeks=2, start_date=start)
        with self.slow(Lesson, 'save'), mock.patch.object(services, '_notify_cancelled') as notify:
            results = self.together(
                lambda: services.cancel_lesson(teacher=self.teacher, lesson=Lesson.objects.get(pk=first.pk), scope='series'),
                lambda: services.cancel_lesson(teacher=self.teacher, lesson=Lesson.objects.get(pk=second.pk), scope='series'))
        self.assertEqual(notify.call_count, 1, results)
        self.assertEqual([type(r).__name__ for r in results], ['list', 'ValidationError'], results)

    def test_two_simultaneous_role_switches_create_one_account(self):
        with self.slow(User, 'save'):
            results = self.together(lambda: switch_to_parent(self.teacher.pk), lambda: switch_to_parent(self.teacher.pk))
        self.assertEqual(User.objects.filter(role=User.Role.PARENT).count(), 1, results)

    def test_absent_notice_from_finish_and_scheduler_together_is_sent_once(self):
        parent = User.objects.create_user('cc_abs', password='x', role=User.Role.PARENT)
        ParentChildLink.objects.get_or_create(parent=parent, student=self.student, defaults={'status': ParentChildLink.Status.APPROVED})
        long_ago = timezone.now() - timedelta(days=2)
        Enrollment.objects.filter(course=self.course).update(created_at=long_ago, joined_at=long_ago)
        began = timezone.now() - timedelta(minutes=30)
        lesson = Lesson.objects.create(
            course=self.course, starts_at=began, status=Lesson.Status.LIVE, live_started_at=began, room_name='cc-abs')
        send = lambda: services.notify_absent_students(Lesson.objects.get(pk=lesson.pk))  # noqa: E731
        with self.slow(services, '_attendance_event'):
            results = self.together(send, send)
        self.assertEqual(sorted(results), [0, 1], results)
        self.assertEqual(Notification.objects.filter(kind='attendance.missed').count(), 1)

    def test_saving_a_quiz_audience_twice_at_once_reports_the_new_student_once(self):
        other = User.objects.create_user('cc_o', password='x', role=User.Role.STUDENT)
        Enrollment.objects.create(course=self.course, student=other, status=Enrollment.Status.APPROVED)
        quiz = Quiz.objects.create(course=self.course, title='T')
        quiz.assigned_students.set([other])
        ids = [str(pk) for pk in Enrollment.objects.filter(course=self.course).values_list('student_id', flat=True)]

        def save():
            return quiz_services.set_audience(teacher=self.teacher, quiz=Quiz.objects.get(pk=quiz.pk), student_ids=ids)

        with self.slow(QuerySet, 'delete'):
            results = self.together(save, save)
        self.assertEqual(sorted(len(newly) for newly in results), [0, len(ids) - 1], results)
