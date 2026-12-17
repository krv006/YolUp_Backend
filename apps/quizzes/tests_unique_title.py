"""Bir o'qituvchida bir xil nomli test bo'lmaydi: nom band bo'lsa 400 "Boshqa nom qo'ying" (2026-12-18)."""
from django.test import TestCase
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.lessons.models import Course
from apps.quizzes import services
from apps.quizzes.models import Quiz

QUESTIONS = [{'text': '2+2?', 'options': [{'text': '4', 'is_correct': True}, {'text': '5', 'is_correct': False}]}]
NO_ANSWER = [{'text': '2+2?', 'options': [{'text': '4', 'is_correct': False}, {'text': '5', 'is_correct': False}]}]


class UniqueNameTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create(username='t1', role=User.Role.TEACHER, is_approved=True)
        self.other = User.objects.create(username='t2', role=User.Role.TEACHER, is_approved=True)

    def make(self, teacher=None, **extra):
        extra.setdefault('topic', 'Kasrlar')
        extra.setdefault('questions', QUESTIONS)
        return services.create_quiz(teacher=teacher or self.teacher, subject='math', **extra)

    def assert_taken(self, call):
        with self.assertRaises(ValidationError) as ctx:
            call()
        self.assertIn("Boshqa nom qo'ying", str(ctx.exception.detail['title']))

    def test_same_name_is_refused_and_nothing_is_saved(self):
        self.make(title='Kamron')
        for name in ('Kamron', 'kamron', '  KAMRON '):
            self.assert_taken(lambda: self.make(title=name))
        self.assertEqual(Quiz.objects.count(), 1)
        self.assertEqual(self.make(title='Kamron1').title, 'Kamron1')  # boshqa nom — mumkin

    def test_empty_title_compares_by_topic(self):
        self.make()
        self.assert_taken(lambda: self.make())
        self.assert_taken(lambda: self.make(title='Kasrlar'))
        self.assertEqual(self.make(title='Kasrlar 2-qism').title, 'Kasrlar 2-qism')

    def test_other_teachers_names_do_not_count(self):
        self.make(title='Nazorat')
        self.assertEqual(self.make(teacher=self.other, title='Nazorat').title, 'Nazorat')

    def test_rename_to_a_taken_name_is_refused(self):
        self.make(title='Nazorat')
        quiz = self.make(title='Boshqa')
        self.assert_taken(lambda: services.update_quiz(teacher=self.teacher, quiz=quiz, title='Nazorat'))
        self.assertEqual(Quiz.objects.get(pk=quiz.pk).title, 'Boshqa')
        services.update_quiz(teacher=self.teacher, quiz=quiz, title='Boshqa')  # o'z nomi bilan to'qnashmaydi

    def test_group_copies_keep_the_original_name(self):
        course = Course.objects.create(teacher=self.teacher, title='G1', subject='math')
        quiz = self.make(title='Nazorat')
        copy = services.assign_copy(teacher=self.teacher, quiz=quiz, course=course)
        self.assertEqual(copy.title, 'Nazorat')

    def test_a_background_draft_with_a_taken_name_cannot_be_published(self):
        self.make(title='Nazorat')
        draft = self.make(title='Nazorat', questions=NO_ANSWER, status=Quiz.Status.DRAFT, check_name=False)
        services.update_quiz(teacher=self.teacher, quiz=draft, questions=QUESTIONS)  # to'ldirildi, lekin nom band
        self.assertEqual(Quiz.objects.get(pk=draft.pk).status, Quiz.Status.DRAFT)
        self.assert_taken(lambda: services.publish_quiz(teacher=self.teacher, quiz=draft))
        services.update_quiz(teacher=self.teacher, quiz=draft, title='Nazorat (yangi)')
        self.assertEqual(Quiz.objects.get(pk=draft.pk).status, Quiz.Status.PUBLISHED)

    def test_api_returns_400_with_the_message(self):
        self.make(title='Kamron')
        client = APIClient()
        client.force_authenticate(self.teacher)
        resp = client.post('/api/v1/quizzes/', {
            'subject': 'math', 'topic': 'X', 'title': 'Kamron', 'questions': QUESTIONS,
        }, format='json')
        self.assertEqual(resp.status_code, 400, resp.content)
        body = resp.json()
        self.assertFalse(body['success'])
        self.assertIn("Boshqa nom qo'ying", str(body['error']))
