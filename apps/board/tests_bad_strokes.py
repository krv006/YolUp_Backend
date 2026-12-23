"""Buzuq chizma 500 bermasin; chizishga ruxsat olgan o'quvchi yangi varaq ochib qo'ymasin (varaq qo'shish o'qituvchida)."""
from django.test import TestCase

from . import tests
from .models import BoardSheet

STROKE = tests.STROKE

HUGE = 10 ** 400


class BadStrokeTests(TestCase):
    # sinf emas, modul import qilinadi: aks holda uning testlari bu yerda qayta yuradi
    setUp, api, url = tests.BoardTests.setUp, tests.BoardTests.api, tests.BoardTests.url

    def draw(self, user, stroke, sheet=0):
        return self.api(user).post(self.url('stroke/'), {'sheet': sheet, 'stroke': stroke}, format='json')

    def test_broken_numbers_are_a_bad_request(self):
        self.client.raise_request_exception = False
        for stroke in (
            {'type': 'text', 'text': 'a', 'x': HUGE},
            {'type': 'math', 'latex': 'a', 'y': HUGE},
            {'type': 'code', 'text': 'a', 'x': HUGE},
            {'type': 'text', 'text': 'a', 'w': HUGE},
            {'type': 'rect', 'x': HUGE, 'y': 0, 'w': 5, 'h': 5},
            {'points': [[HUGE, 0], [1, 1]]},
            {'points': [{'x': 1}, {'x': 2}]},
            {'points': [[0, 0], [1, 1]], 'opacity': HUGE},
        ):
            with self.subTest(stroke=str(stroke)[:60]):
                self.assertIn(self.draw(self.teacher, stroke).status_code, (201, 400))
        self.assertEqual(self.draw(self.teacher, STROKE, sheet=HUGE).status_code, 400)

    def test_granted_student_cannot_open_new_sheets(self):
        self.api(self.teacher).post(self.url('grant/'), {'student_id': str(self.student.id)}, format='json')
        self.assertEqual(self.draw(self.student, STROKE, sheet=0).status_code, 201)  # birinchi sahifa doim bor
        self.assertEqual(self.draw(self.student, STROKE, sheet=7).status_code, 400)
        self.assertEqual(list(BoardSheet.objects.filter(lesson=self.lesson).values_list('index', flat=True)), [0])

    def test_student_draws_on_sheets_the_teacher_added(self):
        self.api(self.teacher).post(self.url('grant/'), {'student_id': str(self.student.id)}, format='json')
        self.assertEqual(self.draw(self.teacher, STROKE, sheet=3).status_code, 201)  # o'qituvchi chizib ham ochadi
        self.assertEqual(self.draw(self.student, STROKE, sheet=3).status_code, 201)
