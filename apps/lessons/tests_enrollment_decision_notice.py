"""Guruhga qo'shilish so'rovi tasdiqlansa yoki rad etilsa, o'quvchiga bildirishnoma boradi (2026-12-06)."""
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment
from apps.notifications.models import NotificationRecipient


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


class EnrollmentDecisionNoticeTests(APITestCase):
    def setUp(self):
        self.teacher = make('ed_t', User.Role.TEACHER)
        self.student = make('ed_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', invite_code='ALG123',
                                            invite_requires_approval=True)

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def join(self):
        r = self.client_for(self.student).post('/api/v1/courses/join/', {'code': 'ALG123'}, format='json')
        self.assertEqual(r.json()['status'], 'pending', r.content)
        return Enrollment.objects.get(course=self.course, student=self.student)

    def respond(self, enrollment, action):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client_for(self.teacher).post(
                '/api/v1/courses/requests/respond/', {'enrollment_id': str(enrollment.id), 'action': action}, format='json',
            )

    def notices(self):
        return list(NotificationRecipient.objects.filter(user=self.student).values_list(
            'notification__kind', 'notification__description', 'notification__link_type', 'notification__link_id',
        ))

    def test_approve_notifies_the_student(self):
        enrollment = self.join()
        self.assertEqual(self.respond(enrollment, 'approve').status_code, 200)
        self.assertEqual(self.notices(), [(
            'enrollment.approved', "«Algebra» guruhiga qo'shilish so'rovingiz tasdiqlandi.", 'course', str(self.course.id),
        )])
        self.respond(enrollment, 'approve')  # takroriy bosish — ikkinchi xabar yo'q
        self.assertEqual(len(self.notices()), 1)

    def test_decline_notifies_the_student(self):
        enrollment = self.join()
        self.respond(enrollment, 'decline')
        self.assertEqual(self.notices(), [(
            'enrollment.declined', "«Algebra» guruhiga qo'shilish so'rovingiz rad etildi.", 'course', str(self.course.id),
        )])

    def test_muted_kind_is_respected(self):
        self.student.muted_kinds = ['enrollment.approved']
        self.student.save(update_fields=['muted_kinds'])
        self.respond(self.join(), 'approve')
        self.assertEqual(self.notices(), [])
