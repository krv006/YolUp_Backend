"""Boshlanmagan yoki bekor qilingan dars doskasi o'quvchiga yopiq; noto'g'ri qiymatlar 500 emas, 400 (2026-12-22)."""
import subprocess
from shutil import which
from unittest import skipUnless

from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from apps.board import services
from apps.board.models import BoardGrant
from apps.lessons.models import Course, Enrollment, Lesson
from root.asgi import application

Status = Lesson.Status


class BoardSetup:
    def setUp(self):
        self.teacher = User.objects.create_user(username='bn_t', password='x', role='teacher', is_approved=True)
        self.student = User.objects.create_user(username='bn_s', password='x', role='student')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        self.lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), duration_min=45, status=Status.SCHEDULED)
        self.url = f'/api/v1/board/{self.lesson.id}/'

    def api(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def status(self, value):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=value)


class BoardBase(BoardSetup, TestCase):
    pass


class NotStartedLessonBoardTests(BoardBase):
    def test_student_opens_the_board_only_after_the_lesson_starts(self):
        for status, code in ((Status.SCHEDULED, 403), (Status.CANCELLED, 403), (Status.LIVE, 200), (Status.FINISHED, 200)):
            self.status(status)
            resp = self.api(self.student).get(self.url)
            self.assertEqual(resp.status_code, code, status)
            self.assertEqual(self.api(self.teacher).get(self.url).status_code, 200, status)  # o'qituvchi oldindan tayyorlaydi

    def test_the_answer_says_why(self):
        body = self.api(self.student).get(self.url).json()
        self.assertEqual(body['error']['message'], 'Dars hali boshlanmagan.')
        self.status(Status.CANCELLED)
        self.assertEqual(self.api(self.student).get(self.url).json()['error']['message'], 'Dars bekor qilingan.')

    def test_a_permission_given_before_the_lesson_works_only_when_it_is_live(self):
        given = self.api(self.teacher).post(f'{self.url}grant/', {'student_id': str(self.student.id)}, format='json')
        self.assertEqual(given.status_code, 200, given.content)
        self.assertTrue(BoardGrant.objects.filter(lesson=self.lesson, student=self.student).exists())
        stroke = {'sheet': 0, 'stroke': {'points': [[1, 1], [5, 5]]}}
        self.assertEqual(self.api(self.student).post(f'{self.url}stroke/', stroke, format='json').status_code, 403)
        self.status(Status.LIVE)
        self.assertIn(self.api(self.student).post(f'{self.url}stroke/', stroke, format='json').status_code, (200, 201))


class NotStartedLessonSocketTests(BoardSetup, TransactionTestCase):
    """Consumer boshqa oqimda ishlaydi va test tranzaksiyasini ko'rmaydi: yozuvlar haqiqatan saqlansin (Postgresda ham o'tadi)."""

    async def close_code(self, user):
        comm = WebsocketCommunicator(application, f'/ws/board/{self.lesson.id}/?token={AccessToken.for_user(user)}')
        await comm.connect()
        code = None if await comm.receive_nothing(timeout=0.3) else (await comm.receive_output()).get('code')
        await comm.disconnect()
        return code

    async def test_socket_is_closed_with_its_own_code_until_the_start(self):
        self.assertEqual(await self.close_code(self.student), 4409)
        await database_sync_to_async(self.status)(Status.LIVE)
        self.assertIsNone(await self.close_code(self.student))


class BadBoardValuesTests(BoardBase):
    def draw(self, stroke):
        return self.api(self.teacher).generic(
            'POST', f'{self.url}stroke/', '{"sheet": 0, "stroke": %s}' % stroke, content_type='application/json')

    def test_wrong_sizes_are_refused_not_crashed(self):
        for stroke in (
            '{"type": "math", "latex": "x^2", "size": "katta"}', '{"type": "math", "latex": "x^2", "size": 1e999}',
            '{"type": "text", "text": "a", "size": 1e999}', '{"type": "text", "text": "a", "size": null}',
        ):
            self.assertEqual(self.draw(stroke).status_code, 400, stroke)

    def test_erase_needs_a_list_of_ids(self):
        for bad in (5, 'abc', [{'a': 1}], [[1]], {'a': 1}):
            resp = self.api(self.teacher).post(f'{self.url}erase/', {'sheet': 0, 'stroke_ids': bad}, format='json')
            self.assertEqual(resp.status_code, 400, bad)

    def test_bulk_permission_needs_a_list_of_students(self):
        for bad in (5, {'a': 1}, 'abc'):
            resp = self.api(self.teacher).post(f'{self.url}grant/', {'student_ids': bad}, format='json')
            self.assertEqual(resp.status_code, 400, bad)


@skipUnless(which('pdftotext'), 'pdftotext kerak')
class BoardPdfTextTests(BoardBase):
    def test_cyrillic_and_uzbek_letters_survive_in_the_pdf(self):
        for text in ('Привет, мир', 'oʻzbek gʻoya'):
            services.add_stroke(user=self.teacher, lesson_id=self.lesson.id, sheet_index=0, stroke={'type': 'text', 'text': text})
        path = services.generate_pdf(self.lesson)
        self.addCleanup(path.unlink)
        text = subprocess.run(['pdftotext', str(path), '-'], capture_output=True, text=True, check=True).stdout
        for word in ('Привет, мир', 'oʻzbek', 'gʻoya'):
            self.assertIn(word, text)
