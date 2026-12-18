"""Dars baholash faqat qatnashgan o'quvchiga; guruhdan chiqib qayta kirgan o'quvchining a'zolik tarixi saqlanadi (2026-12-18 audit)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.lessons import services
from apps.lessons.models import Attendance, Course, Enrollment, EnrollmentHistory, Lesson


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


def api(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


class RateOnlyIfAttendedTests(APITestCase):
    def setUp(self):
        self.teacher = make('ra_t', User.Role.TEACHER)
        self.present = make('ra_p', User.Role.STUDENT)
        self.absent = make('ra_a', User.Role.STUDENT)
        course = Course.objects.create(teacher=self.teacher, title='Tarix')
        for s in (self.present, self.absent):
            Enrollment.objects.create(course=course, student=s, status='approved', joined_at=timezone.now() - timedelta(days=30))
        self.lesson = Lesson.objects.create(course=course, starts_at=timezone.now() - timedelta(days=1), duration_min=60, status=Lesson.Status.FINISHED)
        Attendance.objects.create(lesson=self.lesson, student=self.present, joined_at=self.lesson.starts_at)

    def rate(self, user):
        return api(user).post(f'/api/v1/lessons/{self.lesson.id}/rate/', {'stars': 5}, format='json')

    def test_attended_student_can_rate(self):
        self.assertEqual(self.rate(self.present).status_code, 201)

    def test_absent_student_cannot_rate(self):
        r = self.rate(self.absent)
        self.assertEqual(r.status_code, 403, r.content)

    def test_a_waiting_room_row_without_joining_does_not_count(self):
        Attendance.objects.create(lesson=self.lesson, student=self.absent, joined_at=None)
        self.assertEqual(self.rate(self.absent).status_code, 403)


class RejoinKeepsHistoryTests(APITestCase):
    def setUp(self):
        self.now = timezone.now()
        self.teacher = make('rj_t', User.Role.TEACHER)
        self.student = make('rj_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Biologiya')
        self.first_join = self.now - timedelta(days=30)
        Enrollment.objects.create(course=self.course, student=self.student, status='approved', joined_at=self.first_join)

    def lesson(self, days_ago):
        return Lesson.objects.create(course=self.course, starts_at=self.now - timedelta(days=days_ago), duration_min=60, status=Lesson.Status.FINISHED)

    def leave_and_rejoin(self, left_days_ago=15, back_days_ago=5):
        services.unenroll(course_id=self.course.id, by_user=self.teacher, student_id=self.student.id)
        EnrollmentHistory.objects.filter(course=self.course, student=self.student).update(left_at=self.now - timedelta(days=left_days_ago))
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')  # qayta qo'shildi
        Enrollment.objects.filter(course=self.course, student=self.student).update(absent_to=self.now - timedelta(days=back_days_ago))
        return Enrollment.objects.get(course=self.course, student=self.student)

    def test_unenroll_archives_the_first_join(self):
        services.unenroll(course_id=self.course.id, by_user=self.teacher, student_id=self.student.id)
        history = EnrollmentHistory.objects.get(course=self.course, student=self.student)
        self.assertEqual(history.first_joined_at, self.first_join)
        self.assertFalse(Enrollment.objects.filter(course=self.course, student=self.student).exists())

    def test_rejoining_restores_the_original_join_date_and_records_the_gap(self):
        enrollment = self.leave_and_rejoin()
        self.assertEqual(enrollment.joined_at, self.first_join)
        self.assertEqual(enrollment.absent_from, self.now - timedelta(days=15))
        self.assertIsNotNone(enrollment.absent_to)

    def test_a_brand_new_member_has_no_history_and_no_gap(self):
        fresh = make('rj_new', User.Role.STUDENT)
        e = Enrollment.objects.create(course=self.course, student=fresh, status='approved')
        self.assertIsNotNone(e.joined_at)
        self.assertIsNone(e.absent_from)

    def test_attendance_counts_old_lessons_but_not_the_gap(self):
        before, during, after = self.lesson(20), self.lesson(10), self.lesson(2)
        self.leave_and_rejoin()
        for lesson in (before, after):
            Attendance.objects.create(lesson=lesson, student=self.student, joined_at=lesson.starts_at)
        body = api(self.teacher).get(f'/api/v1/courses/{self.course.id}/attendance/summary/?range=all').json()
        row = body['students'][0]
        self.assertEqual((row['attended_count'], row['attendance_percent']), (2, 100))  # 2/2: yo'qlik davridagi dars hisobga olinmaydi

    def test_student_cards_ignore_the_gap_lesson(self):
        during = self.lesson(10)
        self.leave_and_rejoin()
        rows = api(self.teacher).get(f'/api/v1/lessons/?course={self.course.id}').json()
        rows = rows['results'] if isinstance(rows, dict) else rows
        card = next(r for r in rows if r['id'] == str(during.id))
        self.assertEqual(card['students_count'], 0)  # o'sha paytda guruhda hech kim yo'q edi

    def test_child_attendance_view_uses_the_same_rule(self):
        from apps.analytics.child import attendance_in

        before, during = self.lesson(20), self.lesson(10)
        self.leave_and_rejoin()
        Attendance.objects.create(lesson=before, student=self.student, joined_at=before.starts_at)
        result = attendance_in(self.student, self.now - timedelta(days=40), self.now)
        self.assertEqual((result['attended'], result['total']), (1, 1))
