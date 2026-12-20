"""Faqat ba'zi o'quvchilarga berilgan vazifa hamma joyda bir xil ko'rinadi (2026-12-20): qayerda sanalsa — o'sha joyda ochiladi."""
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.chat.tests_list_realtime import make
from apps.lessons.models import Course, Enrollment, Lesson

from .models import Assignment

HW = '/api/v1/homework/assignments/'


class AudienceConsistencyTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.teacher = make('au_t', User.Role.TEACHER)
        self.mine, self.other = make('au_s1', User.Role.STUDENT), make('au_s2', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Sinov guruh')
        for student in (self.mine, self.other):
            Enrollment.objects.create(course=self.course, student=student, status=Enrollment.Status.APPROVED)
        now = timezone.now()
        self.lesson = Lesson.objects.create(
            course=self.course, starts_at=now - timedelta(hours=1), duration_min=45, status=Lesson.Status.FINISHED)
        self.hw = Assignment.objects.create(
            course=self.course, title='Mashq', lesson=self.lesson, due_at=now + timedelta(hours=8), status='active')
        self.hw.assigned_students.add(self.mine)
        Assignment.objects.create(course=self.course, title='Qoralama', status='draft')

    def get(self, user, url):
        client = APIClient()
        client.force_authenticate(user)
        return client.get(url)

    def parent(self, child):
        user = make(f'au_p_{child.username}', User.Role.PARENT)
        ParentChildLink.objects.create(parent=user, student=child, status='approved')
        return user

    def lesson_card(self, user):
        one = self.get(user, f'/api/v1/lessons/{self.lesson.id}/').json()['assignment']
        rows = self.get(user, '/api/v1/lessons/').json()
        many = next(r for r in (rows['results'] if isinstance(rows, dict) else rows) if r['id'] == str(self.lesson.id))['assignment']
        self.assertEqual(one, many)
        return one

    def counts(self, student):
        """O'quvchi ko'radigan har joydagi son: umumiy ro'yxat, guruh ro'yxati, hisobot, guruhdagi o'zlashtirish."""
        report = self.get(student, '/api/v1/homework/report/').json()
        progress = self.get(self.teacher, f'/api/v1/courses/{self.course.id}/progress/').json()
        row = next(r for r in progress['students'] if r['id'] == str(student.id))
        return [
            len(self.get(student, HW).json()), len(self.get(student, f'{HW}?course={self.course.id}').json()),
            report['subjects'][0]['assignments_total'], row['homework']['total'],
        ]

    def test_assigned_student_sees_and_opens_it_everywhere(self):
        self.assertEqual(self.counts(self.mine), [1, 1, 1, 1])
        self.assertEqual(self.lesson_card(self.mine)['id'], str(self.hw.id))
        body = self.get(self.mine, f'{HW}{self.hw.id}/').json()
        self.assertEqual((body['title'], body['can_submit'], body['submissions']), ('Mashq', True, []))

    def test_other_student_has_it_nowhere(self):
        self.assertEqual(self.counts(self.other), [0, 0, 0, 0])
        self.assertIsNone(self.lesson_card(self.other))
        self.assertEqual(self.get(self.other, f'{HW}{self.hw.id}/').status_code, 404)

    def test_parent_follows_the_child(self):
        for child, total in ((self.mine, 1), (self.other, 0)):
            parent = self.parent(child)
            summary = self.get(parent, f'/api/v1/analytics/child/{child.id}/summary/').json()['homework']
            self.assertEqual((summary['total'], summary['due_soon']), (total, total))
            self.assertEqual(len(self.get(parent, f'{HW}?student={child.id}').json()), total)
            self.assertEqual(len(self.get(parent, HW).json()), total)
            self.assertEqual(self.get(parent, f'{HW}{self.hw.id}/').status_code, 200 if total else 404)
            self.assertEqual(self.lesson_card(parent) is not None, bool(total))

    def test_teacher_keeps_seeing_it(self):
        self.assertEqual(self.lesson_card(self.teacher)['id'], str(self.hw.id))
        self.assertEqual(len(self.get(self.teacher, HW).json()), 2)
