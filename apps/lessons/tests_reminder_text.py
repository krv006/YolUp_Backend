"""Eslatmada sozlamadagi emas, haqiqatan qolgan vaqt yoziladi (2026-12-22)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.homework import services as homework
from apps.homework.models import Assignment
from apps.notifications.models import Notification

from . import services
from .models import Course, Enrollment, Lesson, ReminderPref


class ReminderTextTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='rt_t', password='x', role='teacher', lesson_reminder_minutes=0)
        self.student = User.objects.create_user(username='rt_s', password='x', role='student', lesson_reminder_minutes=60)
        self.parent = User.objects.create_user(username='rt_p', password='x', role='parent')
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status='approved')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        self.now = timezone.now()

    def text(self, kind, contains=''):
        return Notification.objects.filter(kind=kind, description__contains=contains).get().description

    def lesson(self, minutes):
        return Lesson.objects.create(course=self.course, starts_at=self.now + timedelta(minutes=minutes), duration_min=45)

    def test_lesson_created_late_says_the_real_time_left(self):
        self.lesson(5)
        services.send_lesson_reminders(now=self.now)
        self.assertIn('darsi 5 daqiqadan keyin', self.text('lesson_reminder'))

    def test_reminder_on_time_keeps_the_chosen_minutes(self):
        self.lesson(60)
        services.send_lesson_reminders(now=self.now + timedelta(seconds=40))
        self.assertIn('darsi 60 daqiqadan keyin', self.text('lesson_reminder'))

    def test_personal_reminder_says_the_real_time_left(self):
        lesson = self.lesson(7)
        ReminderPref.objects.create(user=self.student, kind='lesson', target_id=lesson.id, minutes_before=30)
        services.send_personal_reminders(now=self.now)
        self.assertIn('7 daqiqadan keyin', self.text('lesson_reminder'))

    def assignment(self, **due):
        return Assignment.objects.create(
            course=self.course, author=self.teacher, title='Vazifa', due_at=self.now + timedelta(**due), published_at=self.now)

    def test_short_homework_deadline_is_not_called_a_day(self):
        self.assignment(hours=3)
        homework.send_deadline_reminders(now=self.now)
        self.assertIn('3 soat qoldi', self.text('homework_due_soon'))

    def test_twenty_minute_deadline_is_not_called_an_hour(self):
        self.assignment(minutes=20)
        homework.send_deadline_reminders(now=self.now)
        self.assertIn('20 daqiqa qoldi', self.text('homework_reminder', 'qoldi'))

    def test_day_ahead_message_stays(self):
        self.assignment(hours=48)
        homework.send_deadline_reminders(now=self.now + timedelta(hours=24, seconds=50))
        self.assertIn('24 soat qoldi', self.text('homework_due_soon'))
