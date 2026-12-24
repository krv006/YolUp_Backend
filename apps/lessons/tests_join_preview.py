"""O'quvchi qo'shilishdan oldin guruhni, so'rov yuborgandan keyin esa o'z so'rovini ko'ra oladi (mobil QA O-06, O-08)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment
from apps.lessons.views import CourseViewSet

REQUESTS = '/api/v1/courses/my-requests/'
PREVIEW = '/api/v1/courses/invite-preview/'


class JoinBase(APITestCase):
    def setUp(self):
        self.teacher = self.user('jp_t', User.Role.TEACHER, is_approved=True, first_name='Nodira', last_name='Aliyeva')
        self.student = self.user('jp_s')
        self.course = self.group('Algebra', invite_code='ABC234', subject='Matematika')

    def user(self, name, role=User.Role.STUDENT, **extra):
        return User.objects.create_user(username=name, password='x', role=role, **extra)

    def group(self, title, **extra):
        return Course.objects.create(teacher=self.teacher, title=title, **extra)


class MyRequestsTests(JoinBase):
    def request_row(self, course, student=None, **extra):
        extra.setdefault('status', Enrollment.Status.PENDING)
        return Enrollment.objects.create(course=course, student=student or self.student, **extra)

    def test_student_sees_only_their_own_waiting_requests(self):
        waiting = self.request_row(self.course)
        self.request_row(self.group('Qabul qilingan'), status=Enrollment.Status.APPROVED)
        self.request_row(self.group('Taklif'), invited_by=self.teacher)  # bu `invitations/` da chiqadi
        self.request_row(self.group('Arxiv', is_active=False))
        self.request_row(self.group('Begonaning so\'rovi'), student=self.user('jp_other'))
        self.client.force_authenticate(self.student)

        response = self.client.get(REQUESTS)

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([(r['id'], r['course_title'], r['status']) for r in response.data['results']],
                         [(str(waiting.id), 'Algebra', 'pending')])

    def test_teacher_does_not_see_students_requests_here(self):
        self.request_row(self.course)
        self.client.force_authenticate(self.teacher)

        self.assertEqual(self.client.get(REQUESTS).data['results'], [])


class InvitePreviewTests(JoinBase):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.student)

    def test_code_shows_the_group_without_joining(self):
        response = self.client.get(PREVIEW, {'code': ' abc234 '})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data, {
            'course_id': str(self.course.id), 'title': 'Algebra', 'subject': 'Matematika',
            'teacher_name': 'Nodira Aliyeva', 'requires_approval': self.course.invite_requires_approval,
            'my_status': None,
        })
        self.assertFalse(Enrollment.objects.filter(student=self.student).exists())

    def test_existing_request_is_reported(self):
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.PENDING)

        self.assertEqual(self.client.get(PREVIEW, {'code': 'ABC234'}).data['my_status'], 'pending')

    def test_bad_codes_behave_like_join(self):
        for query in ({}, {'code': ''}, {'code': 'ZZZ999'}, {'code': 'x' * 5000}, {'code': 'A\x00BC'}):
            self.assertEqual(self.client.get(PREVIEW, query).status_code, 404, query)
        Course.objects.filter(pk=self.course.pk).update(invite_expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.get(PREVIEW, {'code': 'ABC234'}).status_code, 400)
        Course.objects.filter(pk=self.course.pk).update(invite_expires_at=None, is_active=False)
        self.assertEqual(self.client.get(PREVIEW, {'code': 'ABC234'}).status_code, 404)

    def test_only_students_can_look_codes_up(self):
        self.client.force_authenticate(self.teacher)

        self.assertEqual(self.client.get(PREVIEW, {'code': 'ABC234'}).status_code, 403)

    def test_guessing_codes_is_rate_limited_like_join(self):
        for action in ('join', 'invite_preview'):
            view = CourseViewSet()
            view.action = action
            self.assertEqual(view.throttle_scope, 'auth', action)
