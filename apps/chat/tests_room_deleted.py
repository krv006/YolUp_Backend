"""Kurs, klub yoki kanal o'chirilganda chat sahifani yangilamasdan yo'qoladi (`chat_room_deleted`, `removed`)."""
from channels.db import database_sync_to_async
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.lessons import clubs
from apps.lessons.models import Enrollment

from . import channel_service
from .models import ChatRoom
from . import tests_list_realtime as base
from .tests_list_realtime import make


class RoomDeletedTests(TransactionTestCase):
    setUp = base.ChatListRealtimeTests.setUp
    socket = base.ChatListRealtimeTests.socket
    open = base.ChatListRealtimeTests.open
    room_socket = base.ChatListRealtimeTests.room_socket
    notice_socket = base.ChatListRealtimeTests.notice_socket

    async def delete(self, path, user=None):
        def call():
            api = APIClient()
            api.force_authenticate(user or self.teacher)
            return api.delete(path).status_code
        return await database_sync_to_async(call)()

    async def rooms(self, user):
        def call():
            api = APIClient()
            api.force_authenticate(user)
            return [r['id'] for r in api.get('/api/v1/chat/rooms/').json()['results']]
        return await database_sync_to_async(call)()

    async def expect(self, comm, kind, room_id, course_id):
        event = await comm.receive_json_from(timeout=3)
        while event['type'] != 'chat_room_deleted':
            event = await comm.receive_json_from(timeout=3)
        self.assertEqual(event, {'type': 'chat_room_deleted', 'room': room_id, 'kind': kind, 'course_id': course_id})

    async def test_deleting_a_course_reaches_every_member_and_closes_the_open_chat(self):
        room_id, course_id = str(self.room.id), str(self.course.id)
        stranger = await database_sync_to_async(make)('rt_x', User.Role.STUDENT)
        notices = [await self.notice_socket(u) for u in (self.teacher, self.student, self.other)]
        outside = await self.notice_socket(stranger)
        opened = await self.room_socket(self.student)
        self.assertEqual(await self.delete(f'/api/v1/courses/{course_id}/'), 204)
        for comm in notices:
            await self.expect(comm, 'course', room_id, course_id)
            await comm.disconnect()
        self.assertEqual(await opened.receive_json_from(timeout=3), {'type': 'removed', 'reason': 'room_deleted', 'room': room_id})
        closed = await opened.receive_output(timeout=3)
        self.assertEqual((closed['type'], closed.get('code')), ('websocket.close', 4403))
        self.assertTrue(await outside.receive_nothing(timeout=0.4))
        await outside.disconnect()
        self.assertEqual(await self.rooms(self.teacher), [])

    async def test_a_refused_delete_sends_nothing(self):
        notice = await self.notice_socket(self.teacher)
        self.assertIn(await self.delete(f'/api/v1/courses/{self.course.id}/', user=self.student), (403, 404))
        self.assertTrue(await notice.receive_nothing(timeout=0.4))
        await notice.disconnect()

    async def test_deleting_a_club_hides_its_chat_for_everyone(self):
        def build():
            club = clubs.create_club(teacher=self.teacher, title='Speaking', student_ids=[str(self.student.id)])
            assert Enrollment.objects.filter(course=club, student=self.student).exists()
            return club, ChatRoom.objects.get(course=club)
        club, room = await database_sync_to_async(build)()
        self.assertIn(str(room.id), await self.rooms(self.student))
        notice = await self.notice_socket(self.student)
        await database_sync_to_async(clubs.delete_club)(teacher=self.teacher, club_id=club.id)
        await self.expect(notice, 'course', str(room.id), str(club.id))
        await notice.disconnect()
        for user in (self.teacher, self.student):
            self.assertEqual(await self.rooms(user), [str(self.room.id)])
        refused = self.socket(f'/ws/chat/{room.id}/', self.teacher)
        await refused.connect()
        self.assertEqual((await refused.receive_output(timeout=3)).get('code'), 4403)

    async def test_deleting_a_channel_reaches_its_members(self):
        channel = await database_sync_to_async(channel_service.create_channel)(
            teacher=self.teacher, title='Kanal', student_ids=[str(self.student.id)])
        room_id = str(channel.id)
        notice = await self.notice_socket(self.student)
        self.assertEqual(await self.delete(f'/api/v1/chat/channels/{room_id}/'), 204)
        await self.expect(notice, 'channel', room_id, None)
        await notice.disconnect()
