"""Tasodifiy so'rovlar sinovi topgan 500 xatolar (2026-12-22)."""
import tempfile

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.homework.models import Assignment, Submission, SubmissionFile
from apps.lessons.models import Course, Enrollment
from apps.quizzes.models import Quiz


class OddRequestTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='odd_t', password='x', role='teacher', is_approved=True)
        self.student = User.objects.create_user(username='odd_s', password='x', role='student')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        self.client = APIClient()
        self.client.force_authenticate(self.teacher)

    def patch_questions(self, questions):
        self.quiz = Quiz.objects.create(course=self.course, topic='Kasrlar', title='Kasrlar')
        return self.client.patch(f'/api/v1/quizzes/{self.quiz.pk}/', {'questions': questions}, format='json')

    def test_editing_a_quiz_checks_questions_as_strictly_as_creating(self):
        for bad in ({}, {'text': 'a'}, {'type': 'single', 'options': [{'text': 'a'}, {'text': 'b'}]},
                    {'text': 'a', 'type': 'matching', 'pairs': [{'left': 'a'}, {'right': 'b'}]}):
            response = self.patch_questions([bad])
            self.assertEqual(response.status_code, 400, response.content)
            self.assertIn('questions', response.json()['error']['details'])

    def test_a_question_edited_without_a_type_gets_the_defaults(self):
        options = [{'text': '4', 'is_correct': True}, {'text': '5'}]
        response = self.patch_questions([{'text': '2+2?', 'options': options}])
        self.assertEqual(response.status_code, 200, response.content)
        question = self.quiz.questions.get()
        self.assertEqual((question.type, question.points, question.options.count()), ('single', 2, 2))

    def test_conflicts_at_the_edges_of_the_calendar(self):
        for start in ('0001-01-01', '0001-01-01T00:00:00Z', '9999-12-31T23:59:00Z', '9999-12-31T23:59:00-05:00'):
            response = self.client.get('/api/v1/lessons/conflicts/', {'start': start, 'duration': 60})
            self.assertEqual(response.status_code, 400, start)
            self.assertIn('start', response.json()['error']['details'])

    def test_a_submission_with_only_extra_files_opens_the_first_one(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            submission = Submission.objects.create(
                assignment=Assignment.objects.create(course=self.course, title='V'), student=self.student)
            extra = SubmissionFile(submission=submission, original_name='ikkinchi.txt', size=5)
            extra.file.save('x.txt', ContentFile(b'salom'))
            for query in ('', '?index=0', '?index=1'):
                response = self.client.get(f'/api/v1/homework/submissions/{submission.pk}/file/{query}')
                self.assertEqual(response.status_code, 200, query)
                self.assertEqual(b''.join(response.streaming_content), b'salom')
