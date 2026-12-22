"""Tizim o'zi qo'ygan nom band bo'lsa raqam qo'shiladi: ikkinchi mini-test "boshqa nom qo'ying" bilan to'xtamaydi (2026-12-22)."""
from unittest.mock import patch

from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course

from .models import BankQuestion, Question, Quiz

PAYLOAD = {'type': 'single', 'text': 'Kasr nima?', 'options': [{'text': 'a', 'is_correct': True}, {'text': 'b', 'is_correct': False}]}


class AutoNameTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='an_t', password='x', role='teacher', is_approved=True)
        self.course = Course.objects.create(teacher=self.teacher, title='A', subject='math')
        self.client.force_authenticate(self.teacher)

    def mini(self, quiz):
        question = quiz.questions.first()
        with patch('apps.quizzes.llm.enabled', return_value=True):
            return self.client.post('/api/v1/quizzes/ai-generate/mini/', {'quiz_id': str(quiz.id), 'wrong_question_ids': [str(question.id)]}, format='json')

    def test_mini_test_of_an_untitled_quiz_uses_its_topic(self):
        quiz = Quiz.objects.create(author=self.teacher, course=self.course, topic='Kasrlar')
        Question.objects.create(quiz=quiz, text='1+1?')
        response = self.mini(quiz)
        self.assertEqual(response.status_code, 202, response.content)
        self.assertEqual((response.json()['title'], response.json()['topic']), ('Kasrlar — mini-test', 'Kasrlar: xato qilingan mavzular'))

    def test_second_mini_test_gets_a_number(self):
        quiz = Quiz.objects.create(author=self.teacher, course=self.course, title='Kasrlar', topic='Kasrlar')
        Question.objects.create(quiz=quiz, text='1+1?')
        Quiz.objects.create(author=self.teacher, title='Kasrlar — mini-test', topic='x')
        response = self.mini(quiz)
        self.assertEqual(response.status_code, 202, response.content)
        self.assertEqual(response.json()['title'], 'Kasrlar — mini-test (2)')

    def test_second_test_from_the_bank_gets_a_number_unless_the_teacher_named_it(self):
        BankQuestion.objects.create(teacher=self.teacher, text='Kasr nima?', payload=PAYLOAD)
        make = lambda **extra: self.client.post('/api/v1/quizzes/ai-generate/bank/', {'topic': 'Kasr', **extra}, format='json')  # noqa: E731
        first, second = make(), make()
        self.assertEqual([r.status_code for r in (first, second)], [201, 201], second.content)
        self.assertEqual([r.json()['title'] for r in (first, second)], ['Kasr — bankdan', 'Kasr — bankdan (2)'])
        self.assertEqual(make(title='Kasr — bankdan').status_code, 400)
