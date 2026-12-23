"""Dars o'rtasida guruhga qabul qilingan o'quvchi (2026-12-23): darsga kirgan bo'lsa shu dars unga davomatda sanaladi,
kirmagan bo'lsa "kelmadi" bo'lmaydi. Qoida o'quvchi, ota-ona, o'qituvchi va admin ko'radigan hamma hisobda bir xil."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import ParentChildLink, User
from apps.adminpanel.services import with_attendance
from apps.analytics import child
from apps.analytics import selectors as analytics
from apps.lessons import services
from apps.lessons.attendance_summary import course_summary
from apps.lessons.models import Attendance, Course, Enrollment, Lesson
from apps.lessons.serializers import LessonSerializer


class MidLessonJoinTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.began = self.now - timedelta(hours=3)
        self.teacher = User.objects.create_user(username='ml_t', password='x', role='teacher', is_approved=True)
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        self.lesson = Lesson.objects.create(
            course=self.course, starts_at=self.began, duration_min=60, status='finished', first_live_at=self.began)
        self.old = self.member('ml_old', joined_at=self.now - timedelta(days=30), entered=False)
        self.came = self.member('ml_came', joined_at=self.began + timedelta(minutes=10), entered=True)
        self.skipped = self.member('ml_skipped', joined_at=self.began + timedelta(minutes=10), entered=False)
        self.parent = User.objects.create_user(username='ml_p', password='x', role='parent')
        ParentChildLink.objects.create(parent=self.parent, student=self.came, status='approved')

    def member(self, username, *, joined_at, entered):
        student = User.objects.create_user(username=username, password='x', role='student')
        Enrollment.objects.create(course=self.course, student=student, status='approved', joined_at=joined_at)
        if entered:
            Attendance.objects.create(lesson=self.lesson, student=student, joined_at=self.began + timedelta(minutes=12))
        return student

    def child_result(self, student):
        result = child.attendance_in(student, self.now - timedelta(days=1), self.now)
        return result['attended'], result['total']

    def test_the_lesson_counts_for_a_student_who_entered_it(self):
        self.assertEqual(self.child_result(self.came), (1, 1))

    def test_the_lesson_is_not_an_absence_for_a_student_who_did_not_enter(self):
        self.assertEqual(self.child_result(self.skipped), (0, 0))

    def test_a_waiting_room_row_is_not_an_entry(self):
        Attendance.objects.create(lesson=self.lesson, student=self.skipped)
        self.assertEqual(self.child_result(self.skipped), (0, 0))

    def test_a_member_from_before_the_lesson_is_still_absent(self):
        self.assertEqual(self.child_result(self.old), (0, 1))

    def test_group_summary_is_the_same_for_every_viewer(self):
        for viewer in (self.teacher, self.came, self.parent):
            rows = {r['id']: r for r in course_summary(course=self.course, viewer=viewer)['students']}
            row = rows[str(self.came.id)]
            self.assertEqual((row['attended_count'], row['lesson_count'], row['attendance_percent']), (1, 1, 100), viewer.username)
        rows = {r['id']: r for r in course_summary(course=self.course, viewer=self.teacher)['students']}
        self.assertEqual(rows[str(self.skipped.id)]['lesson_count'], 0)

    def test_teacher_and_admin_totals(self):
        row = with_attendance(Lesson.objects.filter(pk=self.lesson.pk)).get()
        self.assertEqual((row.attended, row.enrolled), (1, 2))
        self.assertEqual(analytics._attendance_rate([self.course.id]), 50.0)

    def test_lesson_card_list_and_single_lesson(self):
        client = APIClient()
        client.force_authenticate(self.teacher)
        rows = client.get(f'/api/v1/lessons/?course={self.course.id}').json()
        card = (rows['results'] if isinstance(rows, dict) else rows)[0]
        self.assertEqual(card['students_count'], 2)
        self.assertEqual(LessonSerializer()._students(self.lesson), 2)

    def test_recording_page_rate(self):
        self.assertEqual(services._recording_stats(self.lesson)['attendance_rate'], 50)

    def test_a_student_who_left_the_group_never_pushes_the_rate_over_100(self):
        Enrollment.objects.filter(student__in=[self.old, self.came]).delete()
        row = with_attendance(Lesson.objects.filter(pk=self.lesson.pk)).get()
        self.assertEqual((row.attended, row.enrolled), (0, 0))

    def test_the_card_rate_ignores_students_who_left_the_group(self):
        """2 kishi kirgan, bittasi guruhdan chiqqan: foiz 100 dan oshmaydi."""
        Attendance.objects.create(lesson=self.lesson, student=self.old, joined_at=self.began)
        Enrollment.objects.filter(student=self.old).delete()
        client = APIClient()
        client.force_authenticate(self.teacher)
        rows = client.get(f'/api/v1/lessons/?course={self.course.id}').json()
        card = (rows['results'] if isinstance(rows, dict) else rows)[0]
        self.assertEqual((card['participants_count'], card['students_count'], card['attendance_rate']), (2, 1, 100))
        self.assertEqual(LessonSerializer().get_attendance_rate(self.lesson), 100)
