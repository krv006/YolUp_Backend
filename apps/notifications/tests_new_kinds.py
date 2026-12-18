"""Yangi bildirishnoma turlari ro'yxat kartasida to'g'ri sarlavha va kategoriya oladi (2026-12-18)."""
from django.test import SimpleTestCase

from apps.notifications.serializers import category_of, title_of


class NewKindsDisplayTests(SimpleTestCase):
    def test_homework_submitted(self):
        self.assertEqual(title_of('homework_submitted', 'assignment'), 'Vazifa topshirildi')
        self.assertEqual(category_of('homework_submitted', 'assignment'), 'submission')

    def test_enrollment_requested(self):
        self.assertEqual(title_of('enrollment.requested', 'course'), "Qo'shilish so'rovi")
        self.assertEqual(category_of('enrollment.requested', 'course'), 'member_joined')

    def test_lesson_scheduled(self):
        self.assertEqual(title_of('lesson.scheduled', 'lesson'), 'Yangi dars')
        self.assertEqual(category_of('lesson.scheduled', 'lesson'), 'lesson_reminder')
