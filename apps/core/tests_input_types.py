"""Noto'g'ri turdagi kirish ma'lumoti mijoz xatosi (400), server xatosi (500) emas (2026-12-22)."""
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.chat.models import ChatRoom, Message
from apps.lessons.models import Course, Enrollment, Lesson

from .text import clean_text, parse_moment

BAD = [{'a': 1}, ['x'], True]


class CleanTextTests(SimpleTestCase):
    def test_strings_and_numbers_become_trimmed_text(self):
        self.assertEqual([clean_text(v) for v in (None, '', '  salom ', 12, 1.5)], ['', '', 'salom', '12', '1.5'])

    def test_other_types_are_a_validation_error_on_that_field(self):
        for value in BAD:
            with self.assertRaises(ValidationError) as ctx:
                clean_text(value, 'title')
            self.assertIn('title', ctx.exception.detail)


class ParseMomentTests(SimpleTestCase):
    def test_empty_is_none_and_naive_becomes_aware(self):
        self.assertIsNone(parse_moment('', 'due_at'))
        self.assertTrue(timezone.is_aware(parse_moment('2026-08-05T14:30', 'due_at')))

    def test_impossible_or_wrong_typed_dates_are_validation_errors(self):
        for value in ('2026-13-40T10:00', 'ertaga', 5, *BAD):
            with self.assertRaises(ValidationError) as ctx:
                parse_moment(value, 'due_at')
            self.assertIn('due_at', ctx.exception.detail)


class EndpointInputTests(APITestCase):
    def setUp(self):
        self.client.raise_request_exception = False
        self.teacher = User.objects.create_user('it_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('it_s', password='x', role=User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Kurs', subject='english')
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(course=self.course, title='D', starts_at=timezone.now())
        self.room = ChatRoom.objects.create(kind=ChatRoom.Kind.CHANNEL, teacher=self.teacher, title='K')
        self.message = Message.objects.create(room=self.room, sender=self.teacher, text='salom')

    def check(self, user, method, url, body, expected=400):
        self.client.force_authenticate(user)
        response = getattr(self.client, method)(url, body, format='json')
        self.assertEqual(response.status_code, expected, f'{method} {url} {body!r}: {response.content[:300]}')
        self.assertFalse(response.json()['success'])

    def test_a_json_list_instead_of_an_object_is_400(self):
        for url in ('/api/v1/auth/login/', '/api/v1/homework/assignments/', '/api/v1/support/tickets/',
                    '/api/v1/courses/', f'/api/v1/chat/rooms/{self.room.id}/send/'):
            self.check(self.teacher, 'post', url, [1, 2])

    def test_wrong_typed_text_fields_are_400(self):
        rooms = f'/api/v1/chat/rooms/{self.room.id}'
        for value in BAD:
            self.check(self.teacher, 'post', '/api/v1/chat/channels/', {'title': value})
            self.check(self.teacher, 'post', f'{rooms}/send/', {'text': value})
            self.check(self.teacher, 'post', '/api/v1/support/tickets/', {'subject': value, 'message': 'x'})
            self.check(self.teacher, 'post', '/api/v1/homework/assignments/', {'course_id': str(self.course.id), 'title': value})
            self.check(self.teacher, 'post', '/api/v1/quizzes/import-text/', {'text': value})
            self.check(self.student, 'post', '/api/v1/courses/join/', {'code': value})

    def test_impossible_dates_are_400(self):
        self.check(self.teacher, 'post', '/api/v1/homework/assignments/',
                   {'course_id': str(self.course.id), 'title': 'V', 'due_at': '2026-13-40T10:00'})
