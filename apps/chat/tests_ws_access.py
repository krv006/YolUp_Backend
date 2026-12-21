"""WebSocket orqali ham HTTP bilan bir xil huquq: chiqarilgan, bloklangan va tasdig'i olingan foydalanuvchi (2026-12-22)."""
from unittest.mock import patch

from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from apps.lessons import services as lesson_services
from apps.lessons.models import Course, Enrollment, Lesson
from apps.live import services as live_services

from . import services
from .models import ChatRoom


class SocketAccessTests(TransactionTestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('wa_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('wa_s', password='x', role=User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        self.room = services.ensure_course_room(self.course)
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(
            course=self.course, starts_at=timezone.now(), duration_min=45, status=Lesson.Status.LIVE, room_name='r')
        self.direct = ChatRoom.objects.create(
            kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student, direct_status=ChatRoom.DirectStatus.ACTIVE)

    async def open(self, user, path):
        from root.asgi import application

        comm = WebsocketCommunicator(application, f'/ws/{path}/?token={AccessToken.for_user(user)}')
        await comm.connect(timeout=3)
        return comm

    async def close_code(self, comm):
        while True:
            event = await comm.receive_output(timeout=3)
            if event['type'] == 'websocket.close':
                return event.get('code')

    async def assert_board_closes(self, action, **kwargs):
        comm = await self.open(self.student, f'board/{self.lesson.id}')
        with patch('apps.live.services._remove_from_room', return_value=True):
            await database_sync_to_async(action)(**kwargs)
        self.assertEqual(await self.close_code(comm), 4403)

    async def test_the_board_closes_for_a_student_removed_from_the_group(self):
        await self.assert_board_closes(
            lesson_services.unenroll, course_id=self.course.id, by_user=self.teacher, student_id=self.student.id)

    async def test_the_board_closes_for_a_banned_student(self):
        await self.assert_board_closes(
            live_services.ban_participant, teacher=self.teacher, lesson_id=self.lesson.id, student_id=self.student.id)

    async def test_a_banned_student_cannot_reopen_the_live_board(self):
        with patch('apps.live.services._remove_from_room', return_value=True):
            await database_sync_to_async(live_services.ban_participant)(
                teacher=self.teacher, lesson_id=self.lesson.id, student_id=self.student.id)
        self.assertEqual(await self.close_code(await self.open(self.student, f'board/{self.lesson.id}')), 4403)

    async def test_a_revoked_teacher_is_refused_by_every_socket_that_carries_group_data(self):
        await database_sync_to_async(User.objects.filter(pk=self.teacher.pk).update)(is_approved=False)
        for path in (f'chat/{self.room.id}', f'board/{self.lesson.id}'):
            self.assertEqual(await self.close_code(await self.open(self.teacher, path)), 4403, path)

    async def test_typing_from_a_blocked_person_is_not_shown(self):
        student = await self.open(self.student, f'chat/{self.direct.id}')
        teacher = await self.open(self.teacher, f'chat/{self.direct.id}')
        await student.send_json_to({'type': 'typing'})
        event = await teacher.receive_json_from(timeout=3)
        while event['type'] != 'typing':
            event = await teacher.receive_json_from(timeout=3)
        await database_sync_to_async(ChatRoom.objects.filter(pk=self.direct.pk).update)(
            direct_status=ChatRoom.DirectStatus.BLOCKED)
        with patch('apps.chat.consumers.TYPING_CHECK_SECONDS', 0, create=True):
            await student.send_json_to({'type': 'typing'})
            await student.send_json_to({'type': 'ping'})
            self.assertEqual((await self.until(student, 'pong'))['type'], 'pong')
        self.assertTrue(await teacher.receive_nothing(timeout=0.3))
        for comm in (student, teacher):
            await comm.disconnect()

    @staticmethod
    async def until(comm, kind):
        event = await comm.receive_json_from(timeout=3)
        while event['type'] != kind:
            event = await comm.receive_json_from(timeout=3)
        return event
