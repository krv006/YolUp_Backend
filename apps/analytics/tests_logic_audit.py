"""Hisob-kitob mantig'i: takroriy topshiriq, chiqib ketgan a'zo, qayta qo'shilgan o'quvchi, o'chirilgan klub (2026-12-22)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.quizzes.models import Quiz, QuizAttempt
from apps.homework.models import Assignment, Submission
from apps.lessons.models import Attendance, Course, Enrollment, Lesson

from . import child, selectors


class AuditBase(APITestCase):
    def setUp(self):
        self.now = timezone.now()
        self.teacher = User.objects.create_user('al_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('al_s', password='x', role=User.Role.STUDENT)
        self.parent = User.objects.create_user('al_p', password='x', role=User.Role.PARENT)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        self.course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        self.enrollment = self.enroll(self.student, 60)

    def ago(self, days):
        return self.now - timedelta(days=days)

    def enroll(self, student, days, course=None):
        row = Enrollment.objects.create(
            course=course or self.course, student=student, status=Enrollment.Status.APPROVED, joined_at=self.ago(days))
        return row

    def lesson(self, days):
        return Lesson.objects.create(
            course=self.course, title='D', starts_at=self.ago(days), duration_min=45, status=Lesson.Status.FINISHED)

    def api(self, user, path, code=200):
        client = APIClient()
        client.force_authenticate(user)
        response = client.get(f'/api/v1/{path}')
        self.assertEqual(response.status_code, code, response.content)
        return response.json()


class OwnStatsTests(AuditBase):
    def submit(self, assignment, grade, days):
        row = Submission.objects.create(
            assignment=assignment, student=self.student, status=Submission.Status.DONE, grade_value=grade, overall_score=grade * 20)
        Submission.objects.filter(pk=row.pk).update(created_at=self.ago(days))

    def test_a_resubmission_replaces_the_old_grade_and_keeps_the_first_date(self):
        task = Assignment.objects.create(
            course=self.course, title='V', status=Assignment.Status.ACTIVE, grading='five', due_at=self.ago(5))
        self.submit(task, 2, 6)   # vaqtida topshirgan
        self.submit(task, 4, 3)   # o'qituvchi so'raganidan keyin qayta topshirgan
        data = selectors.student_own_stats(self.student)
        self.assertEqual((data['avg_grade'], data['grades_count'], data['homework_on_time_rate']), (4.0, 1, 100))
        self.assertEqual(data['courses'][0]['grade_avg'], 4.0)


class OwnQuizAverageTests(AuditBase):
    """2026-12-24: o'quvchiga 37,5%, ota-onasiga 75% ko'rinardi: o'quvchida HAMMA urinish, boshqalarda so'nggisi sanalardi."""

    def attempt(self, quiz, score, days):
        row = QuizAttempt.objects.create(quiz=quiz, student=self.student, score=score, max_score=10)
        QuizAttempt.objects.filter(pk=row.pk).update(created_at=self.ago(days))

    def test_a_retake_replaces_the_old_result_everywhere(self):
        first = Quiz.objects.create(course=self.course, title='A', status='published')
        second = Quiz.objects.create(course=self.course, title='B', status='published')
        self.attempt(first, 5, 3)
        self.attempt(second, 0, 2)
        self.attempt(second, 0, 1)
        self.attempt(second, 10, 0)

        data = selectors.student_own_stats(self.student)
        self.assertEqual(data['attempt_count'], 4)          # urinishlar soni hammasi
        self.assertEqual(len(data['recent_attempts']), 4)   # tarix to'liq qoladi
        self.assertEqual(data['avg_percentage'], 75.0)
        self.assertEqual(data['courses'][0]['test_avg'], 75.0)
        parent_side = child._bucket_averages(child._score_points(self.student))['quiz']
        self.assertEqual(data['avg_percentage'], parent_side * 10)
        trend = selectors.student_trends(self.student, 'year')['quiz_avg_score']
        self.assertEqual([value for value in trend if value is not None], [75.0])


class AttendanceRateTests(AuditBase):
    def test_people_who_left_the_group_do_not_raise_the_rate(self):
        gone = User.objects.create_user('al_g', password='x', role=User.Role.STUDENT)
        Attendance.objects.create(lesson=self.lesson(3), student=gone, joined_at=self.ago(3))
        self.assertEqual(selectors._attendance_rate([self.course.id]), 0.0)
        self.assertEqual(selectors._attendance_by_course([self.course.id]), {self.course.id: 0.0})


class ProgressTests(AuditBase):
    """O'qituvchining progress jadvali davomat bilan bir xil a'zolik qoidasidan foydalanadi."""

    def setUp(self):
        super().setUp()
        Enrollment.objects.filter(pk=self.enrollment.pk).update(joined_at=self.ago(20), created_at=self.ago(1))  # qayta qo'shilgan
        self.old, self.recent = self.lesson(30), self.lesson(10)
        Attendance.objects.create(lesson=self.recent, student=self.student, joined_at=self.recent.starts_at)

    def test_the_join_date_is_the_original_one(self):
        task = Assignment.objects.create(course=self.course, title='V', status=Assignment.Status.ACTIVE, due_at=self.ago(5))
        row = self.api(self.teacher, f'courses/{self.course.id}/progress/')['students'][0]
        self.assertEqual(row['joined_at'][:10], self.ago(20).isoformat()[:10])
        self.assertEqual((row['homework']['total'], row['homework']['missed']), (1, 1), task)

    def test_lessons_before_joining_are_not_counted_or_listed(self):
        row = self.api(self.teacher, f'courses/{self.course.id}/progress/')['students'][0]['attendance']
        self.assertEqual((row['attended'], row['total'], row['percent']), (1, 1, 100))
        detail = self.api(self.teacher, f'courses/{self.course.id}/students/{self.student.id}/progress/')
        self.assertEqual([x['lesson_id'] for x in detail['lessons']], [str(self.recent.id)])


class RankMonthTests(AuditBase):
    def test_an_impossible_month_is_a_bad_request(self):
        for month in ('0001-01', '9999-12', '2026-13', 'x'):
            self.api(self.parent, f'analytics/child/{self.student.id}/rank/?course={self.course.id}&month={month}', 400)


class TeacherDashboardTests(AuditBase):
    def test_a_teacher_without_approval_is_refused(self):
        self.api(self.teacher, 'dashboard/teacher/')
        self.teacher.is_approved = False
        self.api(self.teacher, 'dashboard/teacher/', 403)
