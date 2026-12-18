"""E2E auditida (2026-12-18) topilgan qattiqlashtirish: NUL belgisi, davomiylik, parallel so'rovlar, logout, JSON 404."""
from datetime import timedelta
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment, Lesson


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


def api(user=None):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


class Base(APITestCase):
    def setUp(self):
        self.teacher = make('ah_t', User.Role.TEACHER)
        self.student = make('ah_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Fizika')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')


class NullByteTests(Base):
    def test_nul_in_a_json_body_is_a_400_not_a_500(self):
        from apps.chat import services as chat_services

        room = chat_services.ensure_course_room(self.course)
        r = api(self.student).post(f'/api/v1/chat/rooms/{room.id}/messages/', {'text': 'a\u0000b'}, format='json')
        self.assertEqual(r.status_code, 400, r.content)
        self.assertEqual(r.json()['success'], False)

    def test_a_normal_body_with_unicode_still_works(self):
        from apps.chat import services as chat_services

        room = chat_services.ensure_course_room(self.course)
        r = api(self.student).post(f'/api/v1/chat/rooms/{room.id}/messages/', {'text': 'salom 😀 «x»'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)


class LessonDurationTests(Base):
    def post(self, minutes):
        return api(self.teacher).post('/api/v1/lessons/', {
            'course': str(self.course.id), 'starts_at': (timezone.now() + timedelta(days=4)).isoformat(), 'duration_min': minutes,
        }, format='json')

    def test_zero_and_absurd_durations_are_rejected(self):
        self.assertEqual(self.post(0).status_code, 400)
        self.assertEqual(self.post(100000).status_code, 400)

    def test_sane_durations_are_accepted(self):
        self.assertEqual(self.post(1).status_code, 201)
        self.assertEqual(api(self.teacher).post('/api/v1/lessons/', {
            'course': str(self.course.id), 'starts_at': (timezone.now() + timedelta(days=6)).isoformat(), 'duration_min': 240,
        }, format='json').status_code, 201)


class EnrollRaceTests(Base):
    def test_losing_the_creation_race_returns_the_existing_row_not_a_500(self):
        other = make('ah_s2', User.Role.STUDENT)
        Enrollment.objects.create(course=self.course, student=other, status='pending')  # boshqa so'rov allaqachon yaratgan
        from apps.lessons import services

        real = Enrollment.objects.select_for_update
        with mock.patch.object(type(Enrollment.objects), 'select_for_update', side_effect=lambda *a, **k: real(*a, **k).none()):
            enrollment, created = services.enroll(course_id=self.course.id, by_user=other)
        self.assertFalse(created)
        self.assertEqual(enrollment.student_id, other.id)
        self.assertEqual(Enrollment.objects.filter(course=self.course, student=other).count(), 1)


class SubmitLockTests(TransactionTestCase):
    def test_submit_serialises_per_assignment(self):
        from apps.homework import services as hw
        from apps.homework.models import Assignment

        teacher, student = make('sl_t', User.Role.TEACHER), make('sl_s', User.Role.STUDENT)
        course = Course.objects.create(teacher=teacher, title='Kimyo')
        Enrollment.objects.create(course=course, student=student, status='approved')
        a = Assignment.objects.create(course=course, title='V', status=Assignment.Status.ACTIVE)
        seen = []
        real = Assignment.objects.select_for_update

        def spy(*args, **kwargs):
            seen.append(connection.in_atomic_block)
            return real(*args, **kwargs)

        with mock.patch.object(type(Assignment.objects), 'select_for_update', side_effect=spy):
            hw.submit(student=student, assignment_id=a.id, upload=None, comment='javob')
        self.assertTrue(seen and all(seen), seen)


class CancelIdempotentTests(Base):
    def test_a_stale_instance_cannot_cancel_twice_or_notify_twice(self):
        from apps.lessons import services
        from apps.notifications.models import NotificationRecipient

        lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now() + timedelta(days=2), duration_min=45)
        stale = Lesson.objects.get(pk=lesson.pk)  # ikkinchi so'rov holatni hali "scheduled" deb o'qigan
        services.cancel_lesson(teacher=self.teacher, lesson=lesson)
        with self.assertRaises(ValidationError):
            services.cancel_lesson(teacher=self.teacher, lesson=stale)
        n = NotificationRecipient.objects.filter(user=self.student, notification__kind='lesson_cancelled').count()
        self.assertEqual(n, 1)


class LogoutTests(Base):
    def login(self):
        user = make('ah_l', User.Role.STUDENT)
        r = APIClient().post('/api/v1/auth/login/', {'username': 'ah_l', 'password': 'StrongPass123!'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_logout_without_a_body_still_ends_the_session(self):
        tokens = self.login()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(client.get('/api/v1/auth/me/').status_code, 200)
        self.assertEqual(client.post('/api/v1/auth/logout/', {}, format='json').status_code, 204)
        self.assertEqual(client.get('/api/v1/auth/me/').status_code, 401)

    def test_logout_with_a_stale_refresh_still_ends_the_session(self):
        tokens = self.login()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        r = APIClient().post('/api/v1/auth/token/refresh/', {'refresh': tokens['refresh']}, format='json')  # eskisi blacklist'ga tushadi
        self.assertEqual(r.status_code, 200)
        client.post('/api/v1/auth/logout/', {'refresh': tokens['refresh']}, format='json')
        self.assertEqual(client.get('/api/v1/auth/me/').status_code, 401)


class JsonNotFoundTests(APITestCase):
    def test_unknown_api_path_is_a_json_envelope(self):
        r = APIClient().get('/api/v1/no-such-endpoint/')
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r['Content-Type'].split(';')[0], 'application/json')
        self.assertEqual(r.json()['success'], False)
        self.assertEqual(r.json()['error']['code'], 'not_found')
