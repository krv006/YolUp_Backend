"""Arxivlangan guruh va guruhdan chiqarilgan o'quvchiga eslatma bormaydi."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import ParentChildLink, User
from apps.exams.models import Exam
from apps.homework import services as homework_services
from apps.homework.models import Assignment
from apps.notifications.models import NotificationRecipient

from . import services
from .models import Course, Enrollment, Lesson, ReminderPref


class StaleReminderTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('sr_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('sr_s', password='x', role=User.Role.STUDENT)
        self.parent = User.objects.create_user('sr_p', password='x', role=User.Role.PARENT)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        self.course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now() + timedelta(minutes=5), room_name='r')

    def received(self, user):
        return NotificationRecipient.objects.filter(user=user).count()

    def archive(self):
        Course.objects.filter(pk=self.course.pk).update(is_active=False)

    def test_an_archived_group_sends_no_lesson_reminders(self):
        self.archive()
        self.assertEqual(services.send_lesson_reminders(), 0)

    def test_an_archived_group_reports_nobody_absent(self):
        long_ago = timezone.now() - timedelta(days=2)  # o'quvchi darsdan oldin qabul qilingan bo'lsin
        Enrollment.objects.filter(course=self.course).update(created_at=long_ago, joined_at=long_ago)
        Lesson.objects.filter(pk=self.lesson.pk).update(
            status=Lesson.Status.LIVE, starts_at=timezone.now() - timedelta(minutes=30), live_started_at=timezone.now() - timedelta(minutes=30))
        self.archive()
        self.assertEqual(services.send_absence_alerts(), 0)

    def test_an_archived_group_sends_no_deadline_reminders(self):
        now = timezone.now()
        Assignment.objects.create(
            course=self.course, title='V', due_at=now + timedelta(minutes=30), published_at=now - timedelta(days=1))
        self.archive()
        homework_services.send_deadline_reminders()
        self.assertEqual((self.received(self.student), self.received(self.parent)), (0, 0))

    def test_a_removed_student_gets_no_personal_reminder(self):
        later = timezone.now() + timedelta(minutes=10)
        exam = Exam.objects.create(course=self.course, title='E', template_key='custom', starts_at=later, ends_at=later + timedelta(hours=1))
        for kind, target in ((ReminderPref.Kind.LESSON, self.lesson.pk), (ReminderPref.Kind.EXAM, exam.pk)):
            ReminderPref.objects.create(user=self.student, kind=kind, target_id=target, minutes_before=60)
        Enrollment.objects.filter(course=self.course, student=self.student).delete()
        self.assertEqual(services.send_personal_reminders(), 0)
        self.assertFalse(ReminderPref.objects.filter(user=self.student).exists())

    def test_a_member_still_gets_the_personal_reminder(self):
        ReminderPref.objects.create(user=self.student, kind=ReminderPref.Kind.LESSON, target_id=self.lesson.pk, minutes_before=60)
        self.assertEqual(services.send_personal_reminders(), 1)
