"""Shaxsiy chat so'rovi, ochilishi va qabul qilinishi bildirishnomalar ro'yxatiga ham yoziladi (2026-12-05)."""
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.chat.models import ChatRoom
from apps.lessons.models import Course, Enrollment
from apps.notifications.models import NotificationRecipient


def make(username, role, first_name=''):
    user = User(username=username, role=role, first_name=first_name, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


class DirectChatNotificationTests(TestCase):
    def setUp(self):
        self.teacher = make('dn_t', User.Role.TEACHER, 'Ustoz')
        self.student = make('dn_s', User.Role.STUDENT, 'Bobur')

    def post(self, user, path, data):
        api = APIClient()
        api.force_authenticate(user)
        with self.captureOnCommitCallbacks(execute=True):
            return api.post(f'/api/v1/chat/rooms/{path}/', data, format='json')

    def inbox(self, user):
        return list(NotificationRecipient.objects.filter(user=user).select_related('notification')
                    .order_by('notification__created_at').values_list('notification__kind', 'notification__link_id'))

    def test_request_goes_to_the_teacher_inbox_once(self):
        room_id = self.post(self.student, 'direct/request', {'teacher': str(self.teacher.id)}).json()['id']
        self.assertEqual(self.inbox(self.teacher), [('chat.direct_request', room_id)])
        self.assertEqual(self.inbox(self.student), [])
        note = NotificationRecipient.objects.get(user=self.teacher).notification
        self.assertIn('Bobur', note.description)
        self.assertEqual((note.link_type, note.data['reason'], note.data['user_id']),
                         ('chat_room', 'direct_request', str(self.student.id)))
        self.post(self.student, 'direct/request', {'teacher': str(self.teacher.id)})  # takroriy — yangi xabar yo'q
        self.assertEqual(len(self.inbox(self.teacher)), 1)

    def test_accept_notifies_the_student_and_block_does_not(self):
        room_id = self.post(self.student, 'direct/request', {'teacher': str(self.teacher.id)}).json()['id']
        self.post(self.teacher, 'direct/respond', {'room_id': room_id, 'action': 'block'})
        self.assertEqual(self.inbox(self.student), [])
        self.post(self.teacher, 'direct/respond', {'room_id': room_id, 'action': 'accept'})
        self.assertEqual(self.inbox(self.student), [('chat.direct_accept', room_id)])
        self.post(self.teacher, 'direct/respond', {'room_id': room_id, 'action': 'accept'})  # allaqachon ochiq
        self.assertEqual(len(self.inbox(self.student)), 1)

    def test_teacher_opening_a_chat_notifies_the_student(self):
        course = Course.objects.create(teacher=self.teacher, title='Algebra')
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        r = self.post(self.teacher, 'direct/open', {'user_id': str(self.student.id)})
        self.assertIn(r.status_code, (200, 201), r.content)
        self.assertEqual(self.inbox(self.student), [('chat.direct_open', r.json()['id'])])
        self.assertEqual(self.inbox(self.teacher), [])

    def test_muted_kind_is_respected(self):
        User.objects.filter(pk=self.teacher.pk).update(muted_kinds=['chat.direct_request'])
        self.post(self.student, 'direct/request', {'teacher': str(self.teacher.id)})
        self.assertEqual(self.inbox(self.teacher), [])
        self.assertTrue(ChatRoom.objects.filter(teacher=self.teacher, student=self.student).exists())
