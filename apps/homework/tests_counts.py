"""Uy vazifasi sonlari va matnlari: jim qirqilgan javob, noto'g'ri sanoq va cheksiz o'sadigan vaqt (2026-12-22)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment

from . import services
from .models import Assignment, AssignmentFocusEvent, Submission


class HomeworkCountsTests(APITestCase):
    def setUp(self):
        def make(name, role):
            return User.objects.create_user(username=name, password='x', role=role, is_approved=True)

        self.teacher, self.student, self.gone = make('hc_t', 'teacher'), make('hc_s', 'student'), make('hc_g', 'student')
        self.course = Course.objects.create(teacher=self.teacher, title='A')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        self.task = Assignment.objects.create(course=self.course, title='V', status='active')
        self.url = f'/api/v1/homework/assignments/{self.task.id}/'

    def submission(self, student=None, **fields):
        return Submission.objects.create(assignment=self.task, student=student or self.student, comment='javob', **{'status': 'pending_review', **fields})

    def post(self, user, url, data):
        self.client.force_authenticate(user)
        return self.client.post(url, data, format='json')

    def test_long_answer_is_refused_not_cut(self):
        response = self.post(self.student, f'{self.url}submit/', {'comment': 'x' * 10001})
        self.assertEqual(response.status_code, 400, response.content[:200])
        self.assertIn('comment', response.json()['error']['details'])
        self.assertFalse(Submission.objects.exists())
        self.assertIn(self.post(self.student, f'{self.url}submit/', {'comment': 'x' * 10000}).status_code, (200, 201))

    def test_teacher_texts_are_refused_not_cut(self):
        row = self.submission()
        base = f'/api/v1/homework/submissions/{row.id}/'
        for path, data, field in (
            ('review/', {'grade': 5, 'teacher_comment': 'x' * 2001}, 'teacher_comment'),
            ('request-resubmit/', {'comment': 'x' * 2001}, 'comment'),
        ):
            response = self.post(self.teacher, base + path, data)
            self.assertEqual(response.status_code, 400, (path, response.content[:200]))
            self.assertIn(field, response.json()['error']['details'])
        response = self.post(self.student, f'{base}ask-teacher/', {'text': 'x' * 2001})
        self.assertEqual(response.status_code, 400, response.content[:200])

    def test_waiting_count_and_average_ignore_strangers_and_unconfirmed_scores(self):
        self.submission(self.gone)  # guruhdan chiqib ketgan
        self.submission(overall_score=90)  # AI taklifi, o'qituvchi hali tasdiqlamagan
        self.client.force_authenticate(self.teacher)
        row = self.client.get(f'/api/v1/homework/assignments/?course={self.course.id}').json()[0]
        self.assertEqual((row['submitted_count'], row['pending_review_count']), (1, 1))
        self.assertIsNone(self.client.get(self.url).json()['stats']['avg_score'])

    def test_ai_banner_counts_only_ai_checked_work(self):
        now = timezone.now()
        self.submission(checked_at=now, status='done')  # test savollari: AI ishlatilmagan
        self.submission(self.gone, checked_at=now, error="AI baholay olmadi")
        self.assertEqual(services.ai_stats(teacher=self.teacher)['checked'], 0)
        Submission.objects.filter(student=self.gone).update(ai_result={'overall_score': 70}, error='')
        self.assertEqual(services.ai_stats(teacher=self.teacher)['checked'], 1)

    def test_time_away_stops_at_submission(self):
        now = timezone.now()
        row = self.submission()
        Submission.objects.filter(pk=row.pk).update(created_at=now - timedelta(days=7))
        for kind, minutes in (('exit', -30), ('return', -20), ('exit', 5)):  # topshirgandan keyin sahifani yopgan
            event = AssignmentFocusEvent.objects.create(assignment=self.task, student=self.student, kind=kind)
            AssignmentFocusEvent.objects.filter(pk=event.pk).update(created_at=now - timedelta(days=7) + timedelta(minutes=minutes))
        self.client.force_authenticate(self.teacher)
        focus = self.client.get(f'/api/v1/homework/submissions/{row.id}/').json()['focus']
        self.assertEqual((focus['exits'], focus['away_seconds'], focus['total_seconds']), (1, 600, 1800))
