"""O'chirilgan guruhning testi, imtihoni va tekshirilmagan ishi o'qituvchi ro'yxatida qolmaydi (yozuvlar bazada saqlanadi)."""
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.exams.models import Exam
from apps.homework.models import Assignment, Submission
from apps.quizzes.models import Quiz

from . import services
from .models import Course, Enrollment


class DeletedCourseTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('dc_t', password='x', role=User.Role.TEACHER)
        self.student = User.objects.create_user('dc_s', password='x', role=User.Role.STUDENT)
        self.gone = Course.objects.create(title='Eski', subject='math', teacher=self.teacher)
        self.kept = Course.objects.create(title='Yangi', subject='math', teacher=self.teacher)
        for course in (self.gone, self.kept):
            Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
            Quiz.objects.create(course=course, author=self.teacher, title=f'Test {course.title}', status=Quiz.Status.PUBLISHED)
            Exam.objects.create(course=course, created_by=self.teacher, title=f'Imtihon {course.title}', starts_at=timezone.now(), ends_at=timezone.now())
            assignment = Assignment.objects.create(course=course, title='Vazifa', status=Assignment.Status.ACTIVE)
            Submission.objects.create(assignment=assignment, student=self.student, status=Submission.Status.PENDING_REVIEW)
        Quiz.objects.create(author=self.teacher, title='Guruhsiz')
        services.delete_course(teacher=self.teacher, course=self.gone)
        self.client.force_authenticate(self.teacher)

    def titles(self, url):
        data = self.client.get(url).json()
        rows = data['results'] if isinstance(data, dict) else data
        return {row['title'] for row in rows}

    def test_quizzes_of_a_deleted_course_are_hidden_but_kept(self):
        self.assertEqual(self.titles('/api/v1/quizzes/'), {'Test Yangi', 'Guruhsiz'})
        self.assertEqual(Quiz.objects.count(), 3)

    def test_exams_of_a_deleted_course_are_hidden_but_kept(self):
        self.assertEqual(self.titles('/api/v1/exams/'), {'Imtihon Yangi'})
        self.assertEqual(Exam.objects.count(), 2)

    def test_pending_work_of_a_deleted_course_is_not_counted(self):
        self.assertEqual(self.client.get('/api/v1/dashboard/teacher/').json()['submissions_pending'], 1)
        self.assertEqual(self.client.get('/api/v1/homework/assignments/ai-stats/').json()['pending_confirm'], 1)
