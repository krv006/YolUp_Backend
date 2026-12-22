"""Matndagi g'alati belgilar: yarim kesilgan emoji, ko'rinmas boshqaruv belgilari, `=` bilan boshlangan javob (2026-12-22)."""
import asyncio
import io
import json

import docx
import openpyxl
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.chat.models import Message
from apps.chat.services import ensure_course_room
from apps.chat.ws_auth import ResilientJsonMixin
from apps.lessons.models import Course, Enrollment, Lesson
from apps.quizzes.models import AnswerResponse, Question, Quiz, QuizAttempt


class SymbolBase(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='sym_t', password='x', role='teacher', is_approved=True)
        self.student = User.objects.create_user(username='sym_s', password='x', role='student')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')

    def api(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client


class HalfEmojiTests(SymbolBase):
    """Mijoz matnni emoji o'rtasidan kessa (`text.slice(0, 100)`), JSON'da juftsiz `\\ud83d` keladi: bazaga yozib bo'lmaydi."""

    def send(self, raw_text):
        room = ensure_course_room(self.course)
        return self.api(self.student).post(
            f'/api/v1/chat/rooms/{room.id}/messages/', data='{"text": "%s"}' % raw_text, content_type='application/json',
        )

    def test_a_message_cut_in_the_middle_of_an_emoji_is_sent(self):
        response = self.send('salom \\ud83d\\ude00 yana \\ud83d')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Message.objects.get(pk=response.json()['id']).text, 'salom 😀 yana')

    def test_nested_values_are_cleaned_too(self):
        response = self.api(self.teacher).post(
            '/api/v1/quizzes/', content_type='application/json',
            data='{"course": "%s", "topic": "Kasr \\udc00", "questions": [{"type": "text", "text": "2+2 \\ud83d?", '
                 '"accepted_answers": ["4\\ud83d"]}]}' % self.course.id,
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Question.objects.get().text, '2+2 ?')


class SocketTextTests(SimpleTestCase):
    def test_socket_text_is_cleaned_like_the_rest_api(self):
        seen = []

        class Fake(ResilientJsonMixin):
            scope = {'path': '/ws/'}

            async def decode_json(self, raw):
                return json.loads(raw)

            async def receive_json(self, content, **kwargs):
                seen.append(content)

        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(Fake().receive('{"type": "message", "text": "a\\u0000b\\ud83d", "stroke": {"text": "c\\ud83d"}}'))
        finally:
            loop.close()
        self.assertEqual(seen, [{'type': 'message', 'text': 'ab', 'stroke': {'text': 'c'}}])


class ExportSymbolTests(SymbolBase):
    def setUp(self):
        super().setUp()
        self.quiz = Quiz.objects.create(course=self.course, topic='Kasrlar', title='Kasrlar')
        self.question = Question.objects.create(quiz=self.quiz, type='text', text='Word\x0bdan\x07 nusxa', points=1,
                                                answer_key={'answers': ['4']})

    def test_a_quiz_with_control_characters_can_be_downloaded(self):
        for fmt in ('pdf', 'docx', 'xlsx', 'csv', 'json'):
            response = self.api(self.teacher).get(f'/api/v1/quizzes/{self.quiz.id}/export/?type={fmt}&mode=teacher')
            self.assertEqual(response.status_code, 200, (fmt, response.content[:200]))
        content = self.api(self.teacher).get(f'/api/v1/quizzes/{self.quiz.id}/export/?type=docx').content
        self.assertIn('Word dan nusxa', '\n'.join(p.text for p in docx.Document(io.BytesIO(content)).paragraphs))

    def test_results_export_survives_symbols_and_does_not_run_formulas(self):
        attempt = QuizAttempt.objects.create(quiz=self.quiz, student=self.student, score=0, max_score=1)
        AnswerResponse.objects.create(attempt=attempt, question=self.question, given_display='=1+1\x0b', is_correct=False)
        User.objects.filter(pk=self.student.pk).update(first_name='=HYPERLINK("http://x")', last_name='')
        for fmt in ('xlsx', 'csv'):
            response = self.api(self.teacher).get(f'/api/v1/quizzes/{self.quiz.id}/attempts/export/?type={fmt}')
            self.assertEqual(response.status_code, 200, (fmt, response.content[:200]))
        content = self.api(self.teacher).get(f'/api/v1/quizzes/{self.quiz.id}/attempts/export/?type=xlsx').content
        row = openpyxl.load_workbook(io.BytesIO(content))['Natijalar'][2]
        self.assertNotIn('f', [cell.data_type for cell in row])
        self.assertIn('HYPERLINK', row[1].value)


class LongBoardTextTests(SymbolBase):
    def test_long_board_text_is_refused_instead_of_being_cut(self):
        lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), duration_min=45, status='live')
        api, url = self.api(self.teacher), f'/api/v1/board/{lesson.id}/stroke/'
        for stroke, limit in (({'type': 'text', 'x': 1, 'y': 1}, 2000), ({'type': 'code', 'x': 1, 'y': 1}, 6000),
                              ({'type': 'math', 'x': 1, 'y': 1}, 2000)):
            key = 'latex' if stroke['type'] == 'math' else 'text'
            fits = api.post(url, {'sheet': 0, 'stroke': {**stroke, key: 'a' * limit}}, format='json')
            self.assertLess(fits.status_code, 300, fits.content)
            long = api.post(url, {'sheet': 0, 'stroke': {**stroke, key: 'a' * (limit + 1)}}, format='json')
            self.assertEqual(long.status_code, 400, (stroke['type'], long.content))
            self.assertIn(str(limit), str(long.json()['error']['details']))
