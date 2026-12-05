"""`/auth/me/ratings/` va admin `/auth/teachers/<id>/ratings/`: sahifadan mustaqil `summary` (2026-12-05)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Lesson, LessonRating


def make(username, role, **extra):
    user = User(username=username, role=role, **extra)
    user.set_password('StrongPass123!')
    user.save()
    return user


class RatingSummaryTests(APITestCase):
    def setUp(self):
        self.teacher = make('rs_t', User.Role.TEACHER, is_approved=True)
        self.other = make('rs_t2', User.Role.TEACHER, is_approved=True)
        course = Course.objects.create(teacher=self.teacher, title='Algebra')
        stars = [5] * 20 + [4] * 4 + [1]
        for i, value in enumerate(stars):
            lesson = Lesson.objects.create(course=course, starts_at=timezone.now() - timedelta(days=i + 1), status='finished')
            LessonRating.objects.create(lesson=lesson, student=make(f'rs_s{i}', User.Role.STUDENT), stars=value)
        other_course = Course.objects.create(teacher=self.other, title='Fizika')
        lesson = Lesson.objects.create(course=other_course, starts_at=timezone.now(), status='finished')
        LessonRating.objects.create(lesson=lesson, student=make('rs_x', User.Role.STUDENT), stars=1)

    def test_summary_covers_all_pages(self):
        self.client.force_authenticate(self.teacher)
        body = self.client.get('/api/v1/auth/me/ratings/').json()
        self.assertEqual((body['count'], len(body['results'])), (25, 20))
        self.assertEqual(body['summary'], {
            'average': 4.7, 'count': 25, 'distribution': {'5': 20, '4': 4, '3': 0, '2': 0, '1': 1},
        })
        page2 = self.client.get('/api/v1/auth/me/ratings/?page=2').json()
        self.assertEqual((len(page2['results']), page2['summary']['count']), (5, 25))

    def test_no_ratings(self):
        self.client.force_authenticate(make('rs_new', User.Role.TEACHER, is_approved=True))
        body = self.client.get('/api/v1/auth/me/ratings/').json()
        self.assertEqual(body['summary'], {'average': None, 'count': 0, 'distribution': {'5': 0, '4': 0, '3': 0, '2': 0, '1': 0}})

    def test_admin_teacher_ratings_have_summary_too(self):
        self.client.force_authenticate(make('rs_admin', User.Role.ADMIN, is_staff=True))
        body = self.client.get(f'/api/v1/auth/teachers/{self.other.id}/ratings/').json()
        self.assertEqual(body['summary']['count'], 1)
        self.assertEqual(body['summary']['average'], 1.0)
