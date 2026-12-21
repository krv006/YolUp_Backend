"""Backend auditi (2026-12-22): avtomatik baholash va Excel import o'quvchining to'g'ri javobini noto'g'ri demaydi."""
import io
import uuid
from unittest.mock import patch

import openpyxl
from django.test import SimpleTestCase

from . import grading
from .models import Option, Question
from .xlsx_import import parse_xlsx_questions

T = Question.Type


def earned(qtype, key, answer):
    return grading.grade(Question(type=qtype, text='S', points=1, answer_key=key), answer).earned


class GradingTests(SimpleTestCase):
    def test_answer_on_the_edge_of_the_tolerance_is_correct(self):
        """2.1 - 2 = 0.10000000000000009: kasr aniqligi o'quvchidan ball olmasin."""
        for accepted, tolerance, given in (('2', 0.1, '2.1'), ('0.3', 0.1, '0,4'), ('100', 0.01, '99.99')):
            self.assertEqual(earned(T.NUMERIC, {'accepted_answers': [accepted], 'tolerance': tolerance}, {'value_text': given}), 1.0)
        self.assertEqual(earned(T.NUMERIC, {'accepted_answers': ['2'], 'tolerance': 0.1}, {'value_text': '2.11'}), 0.0)

    def test_uzbek_apostrophes_are_the_same_letter(self):
        """Telefon klaviaturasi o‘/oʻ/o' ni turlicha yozadi."""
        for given in ("o'qituvchi", 'o‘qituvchi', 'oʻqituvchi', 'o’qituvchi', 'o`qituvchi'):
            self.assertEqual(earned(T.TEXT, {'accepted_answers': ['Oʻqituvchi']}, {'value_text': given}), 1.0)
            self.assertEqual(earned(T.FILL_BLANK, {'blanks': [{'answers': ["o'qituvchi"]}]}, {'blanks': [given]}), 1.0)
        self.assertEqual(earned(T.TEXT, {'accepted_answers': ["o'q"], 'case_sensitive': True}, {'value_text': 'o‘q'}), 1.0)


class XlsxAnswerColumnTests(SimpleTestCase):
    def parse(self, answer):
        book = openpyxl.Workbook()
        book.active.append(['Savol', 'A', 'B', 'C', 'D', 'E', "To'g'ri javob"])
        book.active.append(['Poytaxt?', 'Toshkent', 'Buxoro', 'Xiva', None, None, answer])
        buffer = io.BytesIO()
        book.save(buffer)
        buffer.seek(0)
        data = parse_xlsx_questions(buffer)
        question = data['questions'][0]
        return [o['text'] for o in question['options'] if o['is_correct']], question.get('type'), [w['reason'] for w in data['warnings']]

    def test_letters_only(self):
        self.assertEqual(self.parse('b'), (['Buxoro'], None, []))
        self.assertEqual(self.parse('A, C'), (['Toshkent', 'Xiva'], 'multiple', []))

    def test_a_word_in_the_answer_column_is_not_taken_for_a_letter(self):
        """"Buxoro" ning birinchi harfi B variantini bildirmaydi: matn variantga mos kelsa o'sha, aks holda ogohlantirish."""
        self.assertEqual(self.parse('Xiva'), (['Xiva'], None, []))
        self.assertEqual(self.parse('Boshqa'), ([], None, ['answer_not_detected']))


class OrderingTests(SimpleTestCase):
    def test_two_equal_items_are_interchangeable(self):
        items = [Option(id=uuid.uuid4(), text=text) for text in ('yuv', 'quriting', 'yuv')]
        with patch('apps.quizzes.grading._options', return_value=items):
            answer = lambda *order: {'order': [str(items[i].id) for i in order]}  # noqa: E731
            self.assertEqual(earned(T.ORDERING, {}, answer(2, 1, 0)), 1.0)
            self.assertEqual(earned(T.ORDERING, {}, answer(1, 0, 2)), 0.0)
