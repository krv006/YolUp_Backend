"""Tahlildagi testlar bir-biridan farqlanadi: nomsiz testda mavzu, takror nomda tartib raqami (2026-12-22)."""
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment
from apps.quizzes.models import Quiz, QuizAttempt


class QuizNameTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='qn_t', password='x', role='teacher', is_approved=True)
        self.student = User.objects.create_user(username='qn_s', password='x', role='student')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')

    def quiz(self, title='', topic='', course=None):
        return Quiz.objects.create(author=self.teacher, course=course or self.course, title=title, topic=topic)

    def attempt(self, quiz, score=5):
        return QuizAttempt.objects.create(quiz=quiz, student=self.student, score=score, max_score=10)

    def names(self, user, url, key):
        self.client.force_authenticate(user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.content)
        return {row.get('quiz_id') or row['id']: row.get('quiz_title') or row.get('title') for row in response.json()[key]}

    def test_untitled_quiz_shows_its_topic_to_the_student(self):
        quiz = self.quiz(topic='Kasrlar')
        self.attempt(quiz)
        self.assertEqual(self.names(self.student, '/api/v1/analytics/me/', 'recent_attempts'), {str(quiz.id): 'Kasrlar'})

    def test_same_names_in_one_group_are_numbered_everywhere(self):
        first, second, other = self.quiz('Test'), self.quiz('test '), self.quiz('Boshqa')
        for quiz in (first, second, other):
            self.attempt(quiz)
        expected = {str(first.id): 'Test', str(second.id): 'test (2)', str(other.id): 'Boshqa'}
        self.assertEqual(self.names(self.student, '/api/v1/analytics/me/', 'recent_attempts'), expected)
        self.assertEqual(self.names(self.teacher, f'/api/v1/analytics/teacher/courses/{self.course.id}/', 'quizzes'), expected)
        self.assertEqual(self.names(self.teacher, f'/api/v1/analytics/teacher/students/{self.student.id}/', 'quizzes'), expected)

    def test_repeated_attempts_of_one_quiz_carry_their_number(self):
        quiz = self.quiz('Test')
        self.attempt(quiz, 3)
        self.attempt(quiz, 8)
        self.client.force_authenticate(self.student)
        rows = self.client.get('/api/v1/analytics/me/').json()['recent_attempts']
        self.assertEqual([(row['score'], row['attempt_number']) for row in rows], [(8, 2), (3, 1)])
