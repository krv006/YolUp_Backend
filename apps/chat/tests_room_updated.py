"""Guruh, klub yoki kanal rasmi/nomi o'zgarsa hamma ekranda sahifani yangilamasdan almashadi (`chat_room_updated`, `room_updated`)."""
import shutil
import tempfile

from channels.db import database_sync_to_async
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.lessons import clubs

from . import channel_service
from . import tests_list_realtime as base
from .models import ChatRoom
from .tests import make_image
from .tests_list_realtime import make

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class RoomUpdatedTests(TransactionTestCase):
    setUp = base.ChatListRealtimeTests.setUp
    socket = base.ChatListRealtimeTests.socket
    open = base.ChatListRealtimeTests.open
    room_socket = base.ChatListRealtimeTests.room_socket
    notice_socket = base.ChatListRealtimeTests.notice_socket

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    async def call(self, method, path, data=None, fmt='json', user=None):
        def run():
            api = APIClient()
            api.force_authenticate(user or self.teacher)
            response = getattr(api, method)(path, data, format=fmt)
            return response.status_code, response.json()
        return await database_sync_to_async(run)()

    def picture(self, field='image'):
        return {field: SimpleUploadedFile('a.png', make_image().read(), content_type='image/png')}

    async def wait(self, comm, kind):
        event = await comm.receive_json_from(timeout=3)
        while event['type'] != kind:
            event = await comm.receive_json_from(timeout=3)
        return event

    async def test_new_group_image_reaches_every_member_and_the_open_chat(self):
        url = f'/api/v1/chat/rooms/{self.room.id}/image/'
        stranger = await database_sync_to_async(make)('ru_x', User.Role.STUDENT)
        notices = [await self.notice_socket(u) for u in (self.teacher, self.student, self.other)]
        outside, opened = await self.notice_socket(stranger), await self.room_socket(self.student)

        code, body = await self.call('post', url, self.picture(), 'multipart')
        self.assertEqual(code, 200, body)
        for comm in notices:
            event = await self.wait(comm, 'chat_room_updated')
            self.assertEqual(
                (event['room'], event['kind'], event['course_id'], event['title'], event['image']),
                (str(self.room.id), 'course', str(self.course.id), 'Realtime', body['image']),
            )
        event = await self.wait(opened, 'room_updated')
        self.assertEqual((event['image'], event['announcement_only']), (body['image'], False))
        self.assertTrue(event['image'].startswith('http'))

        # olib tashlash: javobda ham, hodisada ham eski rasm qolmaydi
        code, body = await self.call('delete', url)
        self.assertEqual((code, body['image']), (200, None))
        self.assertIsNone((await self.wait(notices[1], 'chat_room_updated'))['image'])
        self.assertTrue(await outside.receive_nothing(timeout=0.3))
        for comm in (*notices, outside, opened):
            await comm.disconnect()

    async def test_course_edit_announces_the_avatar_and_title_but_not_unrelated_fields(self):
        url, student = f'/api/v1/courses/{self.course.id}/', await self.notice_socket(self.student)
        code, body = await self.call('patch', url, self.picture('avatar'), 'multipart')
        self.assertEqual(code, 200, body)
        self.assertEqual((await self.wait(student, 'chat_room_updated'))['image'], body['avatar'])
        await self.call('patch', url, {'title': 'Yangi nom'})
        self.assertEqual((await self.wait(student, 'chat_room_updated'))['title'], 'Yangi nom')
        code, _ = await self.call('patch', url, {'lessons_per_week': 3})
        self.assertEqual(code, 200)
        self.assertTrue(await student.receive_nothing(timeout=0.3))
        await student.disconnect()

    async def test_channel_and_club_changes_are_announced(self):
        def prepare():
            channel = channel_service.create_channel(teacher=self.teacher, title='K', student_ids=[str(self.student.id)])
            club = clubs.create_club(teacher=self.teacher, title='Klub')
            return channel, ChatRoom.objects.get(course=club)
        channel, club_room = await database_sync_to_async(prepare)()
        student, teacher = await self.notice_socket(self.student), await self.notice_socket(self.teacher)

        code, body = await self.call('post', f'/api/v1/chat/channels/{channel.id}/image/', self.picture(), 'multipart')
        self.assertEqual(code, 200, body)
        event = await self.wait(student, 'chat_room_updated')
        self.assertEqual((event['kind'], event['course_id'], event['image']), ('channel', None, body['image']))
        await self.call('patch', f'/api/v1/chat/channels/{channel.id}/', {'title': 'K2'})
        self.assertEqual((await self.wait(student, 'chat_room_updated'))['title'], 'K2')

        def rename():
            clubs.update_club(teacher=self.teacher, club_id=club_room.course_id, title='Klub 2')
        await database_sync_to_async(rename)()
        titles = [(await self.wait(teacher, 'chat_room_updated'))['title'] for _ in range(3)]
        self.assertEqual(titles, ['K', 'K2', 'Klub 2'])
        await student.disconnect()
        await teacher.disconnect()
