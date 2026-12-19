"""Profil rasmi yoki ismi o'zgarsa `user_updated` hodisasi o'ziga ham, uni ko'radigan hammaga ham keladi."""
import shutil
import tempfile

from channels.db import database_sync_to_async
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import ParentChildLink, User
from apps.chat import tests_list_realtime as base
from apps.chat.models import ChatRoom, RoomMember
from apps.chat.tests_list_realtime import make

from .realtime import audience
from .tests_avatar import picture

MEDIA = tempfile.mkdtemp()
ME, AVATAR = '/api/v1/auth/me/', '/api/v1/auth/me/avatar/'


@override_settings(MEDIA_ROOT=MEDIA)
class UserUpdatedTests(TransactionTestCase):
    setUp = base.ChatListRealtimeTests.setUp  # teacher, student, other — bitta guruhda
    socket = base.ChatListRealtimeTests.socket
    open = base.ChatListRealtimeTests.open
    notice_socket = base.ChatListRealtimeTests.notice_socket

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    async def call(self, method, path, data=None, fmt='json'):
        def run():
            api = APIClient()
            api.force_authenticate(User.objects.get(pk=self.student.pk))
            response = getattr(api, method)(path, data, format=fmt)
            return response.status_code, response.json() if response.content else None
        return await database_sync_to_async(run)()

    async def wait(self, comm):
        event = await comm.receive_json_from(timeout=3)
        while event['type'] != 'user_updated':
            event = await comm.receive_json_from(timeout=3)
        return event['user']

    async def test_everyone_who_sees_the_student_gets_the_new_picture_at_once(self):
        parent = await database_sync_to_async(make)('uu_p', User.Role.PARENT)
        stranger = await database_sync_to_async(make)('uu_x', User.Role.STUDENT)
        await database_sync_to_async(ParentChildLink.objects.create)(parent=parent, student=self.student, status='approved')
        people = (self.student, self.student, self.teacher, self.other, parent)  # o'zining ikkita qurilmasi
        sockets = [await self.notice_socket(u) for u in people]
        outside = await self.notice_socket(stranger)

        code, body = await self.call('post', AVATAR, {'avatar': picture()}, 'multipart')
        self.assertEqual(code, 200, body)
        self.assertTrue(body['avatar'].startswith('http'))
        for comm in sockets:
            user = await self.wait(comm)
            self.assertEqual((user['id'], user['avatar']), (str(self.student.id), body['avatar']))
            self.assertEqual(set(user), {'id', 'username', 'first_name', 'last_name', 'name', 'role', 'avatar'})  # telefon/email yo'q

        code, body = await self.call('patch', ME, {'first_name': 'Yangi', 'last_name': 'Ism'})
        self.assertEqual(code, 200, body)
        for comm in sockets:
            self.assertEqual((await self.wait(comm))['name'], 'Yangi Ism')

        self.assertEqual((await self.call('patch', ME, {'theme': 'dark', 'bio': 'shaxsiy'}))[0], 200)  # boshqalarga aloqasi yo'q
        self.assertTrue(await sockets[2].receive_nothing(timeout=0.3))

        self.assertEqual((await self.call('delete', AVATAR))[0], 204)
        for comm in sockets:
            self.assertIsNone((await self.wait(comm))['avatar'])
        self.assertTrue(await outside.receive_nothing(timeout=0.3))
        for comm in (*sockets, outside):
            await comm.disconnect()

    def test_audience_covers_channels_and_direct_chats_but_not_blocked_or_declined(self):
        friend, blocked, declined, reader = (make(n, r) for n, r in (
            ('uu_t2', User.Role.TEACHER), ('uu_t3', User.Role.TEACHER), ('uu_p2', User.Role.PARENT), ('uu_r', User.Role.PARENT)))
        ChatRoom.objects.create(kind='direct', teacher=friend, student=self.student)
        ChatRoom.objects.create(kind='direct', teacher=blocked, student=self.student, direct_status='blocked')
        ParentChildLink.objects.create(parent=declined, student=self.student, status='declined')
        channel = ChatRoom.objects.create(kind='channel', teacher=self.teacher, title='K')
        for person in (self.student, reader):
            RoomMember.objects.create(room=channel, user=person)
        self.assertEqual(audience(self.student.id), {u.id for u in (self.student, self.teacher, self.other, friend, reader)})
        self.assertEqual(audience(self.teacher.id), {u.id for u in (self.teacher, self.student, self.other, reader)})

        self.course.is_deleted = True
        self.course.save()
        self.assertNotIn(self.other.id, audience(self.student.id))
