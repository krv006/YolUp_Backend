"""Telefon va taklif kodi faqat haqli odamga ko'rinadi: o'zi, admin, tasdiqlangan bog'lanish, guruh o'qituvchisi (2026-12-22)."""
from rest_framework.test import APIClient, APITestCase

from apps.chat.models import ChatRoom, Message
from apps.lessons.models import Course, Enrollment

from .models import ParentChildLink, User

PHONE = '+998901112233'


class ContactPrivacyTests(APITestCase):
    def setUp(self):
        self.teacher = self.make('cp_t', User.Role.TEACHER, is_approved=True)
        self.student = self.make('cp_s', User.Role.STUDENT)
        self.mate = self.make('cp_m', User.Role.STUDENT)
        self.parent = self.make('cp_p', User.Role.PARENT)
        self.admin = self.make('cp_a', User.Role.ADMIN)
        self.course = Course.objects.create(teacher=self.teacher, title='K', subject='math', is_listed=True)
        for user in (self.student, self.mate):
            Enrollment.objects.create(course=self.course, student=user, status=Enrollment.Status.APPROVED)

    @staticmethod
    def make(username, role, **extra):
        return User.objects.create_user(username, password='x', role=role, phone=PHONE, **extra)

    def get(self, user, path, method='get', **data):
        client = APIClient()
        client.force_authenticate(user)
        response = getattr(client, method)(path, data, format='json') if method != 'get' else client.get(path)
        self.assertLess(response.status_code, 300, response.content)
        return response.json()

    def test_a_pending_link_does_not_reveal_the_students_contacts(self):
        row = self.get(self.parent, '/api/v1/auth/links/request/', 'post', username='cp_s')
        self.assertIsNone(row['student']['phone'])
        self.assertIsNone(row['student']['invite_code'])
        ParentChildLink.objects.update(status=ParentChildLink.Status.APPROVED)
        listed = self.get(self.parent, '/api/v1/auth/links/')
        row = (listed['results'] if isinstance(listed, dict) else listed)[0]
        self.assertEqual(row['student']['phone'], PHONE)
        self.assertEqual(row['student']['invite_code'], self.student.invite_code)

    def test_group_members_do_not_see_each_others_phone_in_the_chat(self):
        room = ChatRoom.objects.create(kind=ChatRoom.Kind.COURSE, course=self.course)
        Message.objects.create(room=room, sender=self.mate, text='salom')
        body = str(self.get(self.student, f'/api/v1/chat/rooms/{room.id}/messages/'))
        self.assertIn('salom', body)
        self.assertNotIn(PHONE, body)
        self.assertNotIn(self.mate.invite_code, body)

    def test_the_course_catalogue_does_not_publish_the_teachers_phone(self):
        self.assertNotIn(PHONE, str(self.get(self.student, f'/api/v1/courses/{self.course.id}/')))

    def test_searching_or_inviting_a_stranger_does_not_reveal_a_phone(self):
        self.make('cp_stranger', User.Role.STUDENT)
        found = self.get(self.teacher, f'/api/v1/courses/{self.course.id}/search-students/?q=cp_stranger')
        self.assertEqual(found[0]['username'], 'cp_stranger')
        self.assertNotIn(PHONE, str(found))
        stranger = User.objects.get(username='cp_stranger')
        Enrollment.objects.create(course=self.course, student=stranger, status=Enrollment.Status.PENDING, invited_by=self.teacher)
        from apps.lessons.serializers import EnrollmentSerializer
        self.assertIsNone(EnrollmentSerializer(Enrollment.objects.get(student=stranger)).data['student']['phone'])

    def test_the_teacher_still_sees_the_phones_of_the_groups_students(self):
        self.assertIn(PHONE, str(self.get(self.teacher, f'/api/v1/courses/{self.course.id}/students/')))

    def test_the_owner_and_the_admin_see_the_phone(self):
        self.assertEqual(self.get(self.student, '/api/v1/auth/me/')['phone'], PHONE)
        self.assertEqual(self.get(self.admin, '/api/v1/auth/users/search/?q=cp_s')[0]['phone'], PHONE)
