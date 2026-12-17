"""Bir o'qituvchining testlari bir xil nom bilan saqlanmaydi (2026-12-18)."""
from django.test import TestCase

from apps.accounts.models import User
from apps.quizzes import services
from apps.quizzes.models import Quiz

QUESTIONS = [{'text': '2+2?', 'options': [{'text': '4', 'is_correct': True}, {'text': '5', 'is_correct': False}]}]


class UniqueTitleTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create(username='t1', role=User.Role.TEACHER, is_approved=True)
        self.other = User.objects.create(username='t2', role=User.Role.TEACHER, is_approved=True)

    def make(self, teacher=None, **extra):
        extra.setdefault('topic', 'Kasrlar')
        return services.create_quiz(teacher=teacher or self.teacher, questions=QUESTIONS, subject='math', **extra)

    def test_same_name_gets_a_number(self):
        self.assertEqual(self.make(title='Nazorat').title, 'Nazorat')
        self.assertEqual(self.make(title='Nazorat').title, 'Nazorat (2)')
        self.assertEqual(self.make(title='nazorat').title, 'nazorat (3)')

    def test_empty_title_falls_back_to_the_topic(self):
        self.assertEqual(self.make().title, '')
        self.assertEqual(self.make().title, 'Kasrlar (2)')
        self.assertEqual(self.make(title='Kasrlar').title, 'Kasrlar (3)')

    def test_other_teachers_names_do_not_count(self):
        self.make(title='Nazorat')
        self.assertEqual(self.make(teacher=self.other, title='Nazorat').title, 'Nazorat')

    def test_rename_to_a_taken_name(self):
        self.make(title='Nazorat')
        quiz = self.make(title='Boshqa')
        quiz = services.update_quiz(teacher=self.teacher, quiz=quiz, title='Nazorat')
        self.assertEqual(quiz.title, 'Nazorat (2)')
        quiz = services.update_quiz(teacher=self.teacher, quiz=quiz, title='Nazorat (2)')
        self.assertEqual(Quiz.objects.get(pk=quiz.pk).title, 'Nazorat (2)')  # o'z nomi bilan to'qnashmaydi

    def test_long_names_stay_within_the_limit(self):
        self.make(title='x' * 200)
        self.assertEqual(self.make(title='x' * 200).title, 'x' * 196 + ' (2)')
