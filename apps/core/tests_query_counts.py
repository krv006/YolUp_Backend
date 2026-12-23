"""Ro'yxatlar so'rovlar soni bo'yicha o'smaydi: yozuv ko'paygani bilan bazaga so'rov ko'paymaydi (N+1 yo'q)."""
from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import ParentChildLink, User
from apps.chat import services as chat
from apps.exams.models import Exam, ExamAttempt, ExamSection
from apps.homework.models import Assignment, Submission, SubmissionFile
from apps.lessons.models import Attendance, Course, Enrollment, Lesson
from apps.quizzes.models import Question, Quiz, QuizAttempt


class QueryCountTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('qc_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('qc_s', password='x', role=User.Role.STUDENT)
        self.parent = User.objects.create_user('qc_p', password='x', role=User.Role.PARENT)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        self.course = self._course('Asosiy')
        self.made = 0

    def _course(self, title):
        course = Course.objects.create(teacher=self.teacher, title=title, subject='math')
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        chat.ensure_course_room(course)
        return course

    def _submission(self, assignment, student):
        submission = Submission.objects.create(assignment=assignment, student=student, file='homework/x.pdf', original_name='x.pdf', status='done')
        SubmissionFile.objects.create(submission=submission, file='homework/y.png', original_name='y.png', size=1)

    def add(self, count):
        now = timezone.now()
        for _number in range(count):
            self.made += 1
            i = self.made
            assignment = Assignment.objects.create(course=self.course, title=f'V{i}', published_at=now, due_at=now + timedelta(days=1))
            self._submission(assignment, self.student)
            quiz = Quiz.objects.create(course=self.course, title=f'T{i}')
            Question.objects.create(quiz=quiz, text='?', order=0)
            QuizAttempt.objects.create(quiz=quiz, student=self.student)

    def count(self, user, path) -> int:
        client = APIClient()
        client.force_authenticate(user)
        with CaptureQueriesContext(connection) as queries:
            response = client.get(path if path.startswith('/') else '/api/v1/' + path)
        self.assertEqual(response.status_code, 200, response.content[:300])
        return len(queries)

    def assert_flat(self, user, path, grow):
        grow(2)
        before = self.count(user, path)
        grow(5)
        self.assertLessEqual(self.count(user, path), before, f'{user.role} {path}')

    def test_teacher_homework_list(self):
        self.assert_flat(self.teacher, 'homework/assignments/', self.add)

    def test_student_homework_list(self):
        self.assert_flat(self.student, 'homework/assignments/', self.add)

    def test_parent_homework_list(self):
        self.assert_flat(self.parent, 'homework/assignments/', self.add)

    def test_teacher_quiz_list(self):
        self.assert_flat(self.teacher, 'quizzes/', self.add)

    def test_student_quiz_list(self):
        self.assert_flat(self.student, 'quizzes/', self.add)

    def test_parent_quiz_list(self):
        self.assert_flat(self.parent, 'quizzes/', self.add)

    def test_teacher_sees_many_submissions_of_one_assignment(self):
        assignment = Assignment.objects.create(course=self.course, title='V', published_at=timezone.now())

        def grow(count):
            for _number in range(count):
                self.made += 1
                student = User.objects.create_user(f'qc_s{self.made}', password='x', role=User.Role.STUDENT)
                Enrollment.objects.create(course=self.course, student=student, status=Enrollment.Status.APPROVED)
                self._submission(assignment, student)

        self.assert_flat(self.teacher, f'homework/assignments/{assignment.pk}/', grow)

    def _more_courses(self, count):
        for _number in range(count):
            self.made += 1
            self._course(f'G{self.made}')

    def test_homework_report_does_not_query_per_course(self):
        self.assert_flat(self.student, 'homework/report/', self._more_courses)

    def test_teacher_chat_rooms(self):
        self.assert_flat(self.teacher, 'chat/rooms/', self._more_courses)

    def test_student_chat_rooms(self):
        self.assert_flat(self.student, 'chat/rooms/', self._more_courses)

    def test_exams_the_student_never_took_cost_nothing_extra(self):
        now = timezone.now()

        def grow(count):
            for _number in range(count):
                exam = Exam.objects.create(
                    course=self.course, title='E', template_key='custom', starts_at=now - timedelta(days=2), ends_at=now - timedelta(days=1))
                ExamSection.objects.create(exam=exam, key='a', title='A')

        self.assert_flat(self.student, 'exams/', grow)

    def _taken_exams(self, count):
        now = timezone.now()
        for _number in range(count):
            self.made += 1
            quiz = Quiz.objects.create(course=self.course, title=f'E{self.made}')
            Question.objects.create(quiz=quiz, text='?', order=0, points=5)
            exam = Exam.objects.create(
                course=self.course, title=f'E{self.made}', template_key='custom', scoring={'type': 'percent'},
                starts_at=now - timedelta(days=2), ends_at=now - timedelta(days=1))
            ExamSection.objects.create(exam=exam, key='a', title='A', quiz=quiz)
            ExamAttempt.objects.create(exam=exam, student=self.student)

    def test_exams_the_student_took(self):
        self.assert_flat(self.student, 'exams/', self._taken_exams)

    def test_parent_exam_list(self):
        self.assert_flat(self.parent, f'exams/?student={self.student.pk}', self._taken_exams)

    def test_parent_sees_child_score_history(self):
        def grow(count):
            self.add(count)
            self._taken_exams(count)

        self.assert_flat(self.parent, f'analytics/child/{self.student.pk}/scores/?range=all', grow)

    def test_parent_children_summary(self):
        def grow(count):
            for _number in range(count):
                self.made += 1
                child = User.objects.create_user(f'qc_c{self.made}', password='x', role=User.Role.STUDENT)
                ParentChildLink.objects.create(parent=self.parent, student=child, status=ParentChildLink.Status.APPROVED)
                Enrollment.objects.create(course=self.course, student=child, status=Enrollment.Status.APPROVED)
                lesson = Lesson.objects.create(
                    course=self.course, starts_at=timezone.now(), status=Lesson.Status.FINISHED, room_name=f'qc-{self.made}')
                Attendance.objects.create(lesson=lesson, student=child, joined_at=timezone.now())

        self.assert_flat(self.parent, 'analytics/children/summary/', grow)

    def test_admin_teacher_subscription_page(self):
        admin = User.objects.create_user('qc_a', password='x', role=User.Role.ADMIN)

        def grow(count):
            for _number in range(count):
                self.made += 1
                course = self._course(f'G{self.made}')
                Lesson.objects.create(course=course, starts_at=timezone.now(), status=Lesson.Status.FINISHED, room_name=f'qa-{self.made}')

        path = f'/api/admin/v1/teachers/{self.teacher.pk}/subscription'
        self.count(admin, path)  # birinchi so'rov obunani yaratadi: u o'lchovga aralashsa o'sish yashirinib qoladi
        self.assert_flat(admin, path, grow)

    def test_parent_homework_report(self):
        self.assert_flat(self.parent, f'homework/report/?student_id={self.student.pk}', self._more_courses)
