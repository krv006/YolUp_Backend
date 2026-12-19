"""Ota-ona chatlarida o'qituvchilar, bog'lanish so'rovi bildirishnomasi va birinchi email (2026-12-16)."""
from rest_framework.test import APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.lessons.models import Course, Enrollment
from apps.notifications.models import NotificationRecipient

from . import selectors
from . import services as chat_services
from .models import ChatRoom


class ParentRoomsTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('t1', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('s1', password='x', role=User.Role.STUDENT)
        self.parent = User.objects.create_user('p1', password='x', role=User.Role.PARENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Ingliz', subject='english')

    def request_link(self):
        self.client.force_authenticate(self.parent)
        return self.client.post('/api/v1/auth/links/request/', {'username': 's1'}, format='json')

    def test_student_sees_request_and_gets_one_notification(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.request_link().status_code, 201)
            self.request_link()
        self.assertEqual(NotificationRecipient.objects.filter(user=self.student, notification__kind='link.request').count(), 1)
        self.client.force_authenticate(self.student)
        self.assertIn('p1', str(self.client.get('/api/v1/auth/links/').json()))

    def test_teachers_appear_after_approval_and_after_later_enrollment(self):
        link = ParentChildLink.objects.create(parent=self.parent, student=self.student)
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        self.assertFalse(ChatRoom.objects.filter(student=self.parent).exists())
        link.status = ParentChildLink.Status.APPROVED
        link.save()
        other = User.objects.create_user('t2', password='x', role=User.Role.TEACHER, is_approved=True)
        Enrollment.objects.create(
            course=Course.objects.create(teacher=other, title='Math', subject='math'), student=self.student,
            status=Enrollment.Status.APPROVED,
        )
        self.client.force_authenticate(self.parent)
        body = str(self.client.get('/api/v1/chat/rooms/').json())
        self.assertEqual(ChatRoom.objects.filter(student=self.parent, direct_status='active').count(), 2)
        for room in ChatRoom.objects.filter(student=self.parent):
            self.assertIn(str(room.id), body)

    def test_blocked_room_stays_blocked(self):
        ChatRoom.objects.create(kind='direct', teacher=self.teacher, student=self.parent, direct_status='blocked')
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status='approved')
        self.assertEqual(ChatRoom.objects.get(student=self.parent).direct_status, 'blocked')

    def test_first_email_needs_no_password_but_later_ones_do(self):
        from rest_framework.exceptions import ValidationError

        from apps.accounts import services
        services.email_change_request(user=self.parent, email='a@example.com')
        self.parent.email, self.parent.email_verified = 'a@example.com', True
        self.parent.save()
        self.client.force_authenticate(self.parent)
        self.assertEqual(self.client.patch('/api/v1/auth/me/', {'email': ''}, format='json').status_code, 400)
        self.parent.email_verified = False  # tasdiq tushsa ham belgi qoladi
        self.parent.save()
        with self.assertRaises(ValidationError):
            services.email_change_request(user=self.parent, email='evil@example.com')

    def test_unlinked_parent_cannot_write_to_teacher(self):
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        link = ParentChildLink.objects.create(parent=self.parent, student=self.student, status='approved')
        room = ChatRoom.objects.get(student=self.parent)
        self.assertTrue(selectors.can_write(self.parent, room))
        link.status = ParentChildLink.Status.DECLINED
        link.save()
        room = ChatRoom.objects.get(pk=room.pk)
        self.assertFalse(selectors.can_write(self.parent, room))
        self.assertTrue(selectors.can_write(self.teacher, room))  # o'qituvchi istalgan kuzatuvchiga yozadi (2026-12-19)
        chat_services.send_message(user=self.teacher, room_id=room.id, text='Salom')
        room.refresh_from_db()
        self.assertTrue(selectors.can_write(self.parent, room))  # o'qituvchi o'zi yozdi — endi javob bera oladi
