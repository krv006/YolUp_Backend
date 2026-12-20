"""Guruh sozlamasi `allow_downloads`: o'chiq bo'lsa a'zolar faylni faqat platforma ichida ko'radi, yuklab ololmaydi va uzata olmaydi."""
import shutil
import tempfile

from channels.db import database_sync_to_async
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment

from . import services
from . import tests_list_realtime as base
from .models import ChatRoom
from .tests import make_image
from .tests_list_realtime import make

MEDIA = tempfile.mkdtemp()


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def client(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


def png():
    return SimpleUploadedFile('a.png', make_image().read(), content_type='image/png')


def upload(user, room, file):
    message = services.send_message_ex(user=user, room_id=room.id, text='', uploads=[file])[0]
    return message, message.files.get()


@override_settings(MEDIA_ROOT=MEDIA)
class DownloadPermissionTests(TestCase):
    def setUp(self):
        self.teacher, self.student = make('dl_t', User.Role.TEACHER), make('dl_s', User.Role.STUDENT)
        self.other = make('dl_o', User.Role.STUDENT)
        course = Course.objects.create(teacher=self.teacher, title='A')
        self.room = services.ensure_course_room(course)
        for person in (self.student, self.other):
            Enrollment.objects.create(course=course, student=person, status=Enrollment.Status.APPROVED)
        self.url = f'/api/v1/chat/rooms/{self.room.id}/'

    def switch(self, value, user=None, room=None):
        return client(user or self.teacher).patch(f'/api/v1/chat/rooms/{(room or self.room).id}/', {'allow_downloads': value}, format='json')

    def file(self, user, row, query=''):
        return client(user).get(f'/api/v1/chat/attachments/{row.id}/{query}')

    def test_open_by_default_and_download_saves_the_file(self):
        _m, row = upload(self.teacher, self.room, png())
        body = client(self.student).get(self.url).json()
        self.assertEqual((body['allow_downloads'], body['capabilities']['download'], body['capabilities']['manage_downloads']), (True, True, False))
        self.assertTrue(self.file(self.student, row)['Content-Disposition'].startswith('inline'))
        saved = self.file(self.student, row, '?download=1')
        self.assertEqual(saved.status_code, 200)
        self.assertTrue(saved['Content-Disposition'].startswith('attachment'))

    def test_only_the_teacher_switches_and_bad_values_are_refused(self):
        self.assertEqual(self.switch(False, self.student).status_code, 403)
        for bad in ('ha', None, ''):
            self.assertEqual(self.switch(bad).status_code, 400)
        self.assertEqual(client(self.teacher).patch(self.url, {}, format='json').status_code, 400)
        body = self.switch(False).json()
        self.assertEqual((body['allow_downloads'], body['capabilities']['download'], body['capabilities']['manage_downloads']), (False, True, True))
        self.assertTrue(self.switch(True).json()['allow_downloads'])

    def test_closed_group_lets_members_view_but_not_save(self):
        image_message, image = upload(self.teacher, self.room, png())
        _m, text = upload(self.teacher, self.room, SimpleUploadedFile('a.txt', b'salom'))
        self.switch(False)
        for query in ('', '?thumb=1'):  # ko'rish ochiq
            self.assertEqual(self.file(self.student, image, query).status_code, 200)
        self.assertEqual(client(self.student).get(f'/api/v1/chat/attachments/{text.id}/preview/').json()['text'], 'salom')
        refused = [
            self.file(self.student, image, '?download=1'), self.file(self.student, image, '?thumb=1&download=1'),
            self.file(self.student, text), client(self.student).get(f'/api/v1/chat/files/{image_message.id}/?download=1'),
        ]
        for response in refused:
            self.assertEqual((response.status_code, response.json()['error']['code']), (403, 'download_forbidden'))
        for row in (image, text):
            self.assertEqual(self.file(self.teacher, row, '?download=1').status_code, 200)
        _m, mine = upload(self.student, self.room, png())
        self.assertEqual(self.file(self.student, mine, '?download=1').status_code, 200)  # o'zi yuborgan
        self.assertEqual(self.file(self.other, mine, '?download=1').status_code, 403)

    def test_closed_group_files_cannot_be_forwarded_by_members(self):
        message, _row = upload(self.teacher, self.room, png())
        plain = services.send_message(user=self.teacher, room_id=self.room.id, text='matn')
        direct = ChatRoom.objects.create(kind='direct', teacher=self.teacher, student=self.student)
        self.switch(False)
        path = f'/api/v1/chat/rooms/{direct.id}/forward/'
        self.assertEqual(client(self.student).post(path, {'message_ids': [str(message.id)]}, format='json').status_code, 403)
        self.assertEqual(client(self.student).post(path, {'message_ids': [str(plain.id)]}, format='json').status_code, 201)
        self.assertEqual(client(self.teacher).post(path, {'message_ids': [str(message.id)]}, format='json').status_code, 201)

    def test_message_and_file_list_flags(self):
        message, _row = upload(self.teacher, self.room, png())
        self.switch(False)
        for user, allowed in ((self.student, False), (self.teacher, True)):
            rows = client(user).get(f'{self.url}messages/').json()
            rows = rows['results'] if isinstance(rows, dict) else rows
            caps = next(r for r in rows if r['id'] == str(message.id))['capabilities']
            self.assertEqual((caps['download'], caps['forward']), (allowed, allowed))
            for query in ('?kind=media', '?kind=media&limit=5'):
                listed = client(user).get(f'{self.url}attachments/{query}').json()['results'][0]
                self.assertEqual(listed['can_download'], allowed)

    def send(self, user, room=None, **data):
        return client(user).post(f'/api/v1/chat/rooms/{(room or self.room).id}/send/', {'file': png(), **data}, format='multipart')

    def flags(self, user, message_id, room=None):
        rows = client(user).get(f'/api/v1/chat/rooms/{(room or self.room).id}/messages/').json()
        row = next(r for r in (rows['results'] if isinstance(rows, dict) else rows) if r['id'] == message_id)
        return row['allow_download'], row['capabilities']['download'], row['capabilities']['forward']

    def test_sender_closes_downloads_for_one_file(self):
        self.assertIs(self.send(self.student).json()['allow_download'], True)  # standart ochiq
        sent = self.send(self.student, allow_download='false')
        self.assertEqual(sent.status_code, 201, sent.content)
        body = sent.json()
        row = services.Message.objects.get(pk=body['id']).files.get()
        self.assertEqual((body['allow_download'], body['capabilities']['download']), (False, True))
        self.assertEqual(self.file(self.student, row, '?download=1').status_code, 200)
        for user in (self.other, self.teacher):  # guruhda ochiq bo'lsa ham, o'qituvchiga ham yopiq
            self.assertEqual(self.flags(user, body['id']), (False, False, False))
            self.assertEqual(self.file(user, row).status_code, 200)
            refused = self.file(user, row, '?download=1')
            self.assertEqual((refused.status_code, refused.json()['error']['code']), (403, 'download_forbidden'))
            self.assertIn('yuborgan odam', refused.json()['error']['message'])

    def test_bad_value_and_text_only_message(self):
        self.assertEqual(self.send(self.student, allow_download='ha').status_code, 400)
        text = client(self.student).post(f'{self.url}send/', {'text': 'salom', 'allow_download': False}, format='json').json()
        self.assertIs(text['allow_download'], True)
        self.assertEqual(client(self.student).patch(f"/api/v1/chat/messages/{text['id']}/", {'allow_download': False}, format='json').status_code, 400)

    def test_works_in_direct_chat_and_survives_forwarding(self):
        direct = ChatRoom.objects.create(kind='direct', teacher=self.teacher, student=self.student)
        body = self.send(self.teacher, direct, allow_download='false').json()
        self.assertEqual(self.flags(self.student, body['id'], direct), (False, False, False))
        refused = client(self.student).post(f'{self.url}forward/', {'message_ids': [body['id']]}, format='json')
        self.assertEqual(refused.status_code, 403)
        copy = client(self.teacher).post(f'{self.url}forward/', {'message_ids': [body['id']]}, format='json').json()
        copy = copy[0] if isinstance(copy, list) else copy['messages'][0]
        self.assertEqual(self.flags(self.student, copy['id']), (False, False, False))

    def test_sender_changes_it_later_without_touching_the_text(self):
        body = self.send(self.student, text='rasm').json()
        path = f"/api/v1/chat/messages/{body['id']}/"
        self.assertEqual(client(self.teacher).patch(path, {'allow_download': False}, format='json').status_code, 403)
        self.assertEqual(client(self.student).patch(path, {'allow_download': 'x'}, format='json').status_code, 400)
        changed = client(self.student).patch(path, {'allow_download': False}, format='json').json()
        self.assertEqual((changed['allow_download'], changed['text'], changed['edited_at']), (False, 'rasm', None))
        both = client(self.student).patch(path, {'allow_download': True, 'text': 'yangi'}, format='json').json()
        self.assertEqual((both['allow_download'], both['text']), (True, 'yangi'))

    def test_group_setting_still_wins_over_an_open_file(self):
        body = self.send(self.student, allow_download='true').json()
        self.switch(False)
        self.assertEqual(self.flags(self.other, body['id']), (True, False, False))

    def test_channel_owner_switches_and_direct_chat_has_no_setting(self):
        channel = ChatRoom.objects.create(kind='channel', teacher=self.teacher, title='K')
        self.assertFalse(self.switch(False, room=channel).json()['allow_downloads'])
        direct = ChatRoom.objects.create(kind='direct', teacher=self.teacher, student=self.student)
        self.assertEqual(self.switch(False, room=direct).status_code, 403)


@override_settings(MEDIA_ROOT=MEDIA)
class DownloadRealtimeTests(TransactionTestCase):
    setUp = base.ChatListRealtimeTests.setUp
    socket = base.ChatListRealtimeTests.socket
    open = base.ChatListRealtimeTests.open
    room_socket = base.ChatListRealtimeTests.room_socket
    notice_socket = base.ChatListRealtimeTests.notice_socket

    async def wait(self, comm, kind):
        event = await comm.receive_json_from(timeout=3)
        while event['type'] != kind:
            event = await comm.receive_json_from(timeout=3)
        return event

    async def test_switch_reaches_everyone_and_the_open_chat_follows_it(self):
        notice, opened = await self.notice_socket(self.student), await self.room_socket(self.student)
        for value in (False, True):
            await database_sync_to_async(services.set_allow_downloads)(teacher=self.teacher, room_id=self.room.id, value=value)
            self.assertIs((await self.wait(notice, 'chat_room_updated'))['allow_downloads'], value)
            self.assertIs((await self.wait(opened, 'room_updated'))['allow_downloads'], value)
            await database_sync_to_async(upload)(self.teacher, self.room, png())
            caps = (await self.wait(opened, 'message'))['message']['capabilities']
            self.assertEqual((caps['download'], caps['forward']), (value, value))
        for comm in (notice, opened):
            await comm.disconnect()

    async def test_open_chat_follows_the_sender_choice_for_one_file(self):
        opened = await self.room_socket(self.student)
        message, _row = await database_sync_to_async(upload)(self.teacher, self.room, png())
        await self.wait(opened, 'message')
        for value in (False, True):
            await database_sync_to_async(services.set_message_download)(user=self.teacher, message_id=message.id, value=value)
            body = (await self.wait(opened, 'message_updated'))['message']
            self.assertEqual((body['allow_download'], body['capabilities']['download'], body['capabilities']['forward']), (value, value, value))
        await opened.disconnect()
