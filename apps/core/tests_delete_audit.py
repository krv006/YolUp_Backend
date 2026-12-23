"""O'quvchi ishini yoki o'qituvchi faylini butunlay o'chiradigan har amal kim, nimani o'chirganini audit'ga yozadi."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.accounts import services as account_services
from apps.accounts.models import TeacherCertificate, User
from apps.core.models import AuditLog
from apps.exams import services as exam_services
from apps.exams.models import Exam, ExamTemplate
from apps.homework import services as homework_services
from apps.homework.models import Assignment
from apps.lessons import services as lesson_services
from apps.lessons.models import Course, Lesson, LessonRecording
from apps.quizzes import services as quiz_services
from apps.quizzes.models import Quiz


class DeletionAuditTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('da_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        self.lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now() - timedelta(days=1), status=Lesson.Status.FINISHED)

    def assert_logged(self, action, target):
        row = AuditLog.objects.get(action=action)
        self.assertEqual((row.actor, row.target_id), (self.teacher, str(target)))

    def test_assignment(self):
        assignment = Assignment.objects.create(course=self.course, title='V')
        pk = assignment.pk
        homework_services.delete_assignment(teacher=self.teacher, assignment_id=pk)
        self.assert_logged('homework.delete', pk)

    def test_quiz(self):
        quiz = Quiz.objects.create(course=self.course, title='T')
        pk = quiz.pk
        quiz_services.delete_quiz(teacher=self.teacher, quiz=quiz)
        self.assert_logged('quiz.delete', pk)

    def test_exam_and_template(self):
        later = timezone.now() + timedelta(days=2)
        exam = Exam.objects.create(course=self.course, title='E', template_key='custom', starts_at=later, ends_at=later + timedelta(hours=1))
        pk = exam.pk
        exam_services.delete_exam(teacher=self.teacher, exam=exam)
        self.assert_logged('exam.delete', pk)
        template = ExamTemplate.objects.create(owner=self.teacher, name='Sh')
        pk = template.pk
        exam_services.delete_template(owner=self.teacher, template_id=pk)
        self.assert_logged('exam_template.delete', pk)

    def test_recording(self):
        LessonRecording.objects.create(lesson=self.lesson)
        lesson_services.delete_recording(teacher=self.teacher, lesson=self.lesson)
        self.assert_logged('recording.delete', self.lesson.pk)

    def test_certificate(self):
        certificate = TeacherCertificate.objects.create(teacher=self.teacher, file='certificates/yoq.pdf', title='S')
        pk = certificate.pk
        account_services.delete_certificate(teacher=self.teacher, certificate_id=pk)
        self.assert_logged('certificate.delete', pk)
