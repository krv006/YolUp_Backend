"""Avtomatik yakunlangan darsning yozuvi guruhga faqat o'qituvchi "ha" deb tanlagan bo'lsa yuboriladi."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User

from . import services
from .models import Course, Lesson, LessonRecording


class AutoFinishRecordingTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('af_t', password='x', role=User.Role.TEACHER)
        self.course = Course.objects.create(title='Algebra', subject='math', teacher=self.teacher)

    def posted(self, choice):
        started = timezone.now() - timedelta(hours=5)
        lesson = Lesson.objects.create(
            course=self.course, title='Dars', starts_at=started, duration_min=45, status=Lesson.Status.LIVE,
            live_started_at=started, post_recording=choice,
        )
        self.assertEqual(services.auto_finish_expired_lessons(), 1)
        return LessonRecording.objects.get(lesson=lesson).post_to_chat

    def test_a_teacher_who_was_not_asked_does_not_share_the_recording(self):
        self.assertIs(self.posted(None), False)

    def test_a_no_choice_is_respected(self):
        self.assertIs(self.posted(False), False)

    def test_a_yes_choice_shares_the_recording(self):
        self.assertIs(self.posted(True), True)
