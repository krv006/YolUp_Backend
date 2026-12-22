"""Tahrirlash va o'chirish bazaga tushadi va hamma ekranda bir xil ko'rinadi: guruh, kanal, guruh rasmi, ovozli xabar."""
import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.chat.models import ChatRoom, Message, RoomMember
from apps.chat.services import ensure_course_room
from apps.lessons.models import Attendance, Course, Enrollment, EnrollmentHistory, FocusEvent, Lesson


class PersistenceTests(APITestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.teacher = User.objects.create_user(username='ps_t', password='x', role='teacher', is_approved=True)
        self.stranger = User.objects.create_user(username='ps_t2', password='x', role='teacher', is_approved=True)
        self.student = User.objects.create_user(username='ps_s', password='x', role='student')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        self.room = ensure_course_room(self.course)
        self.url = f'/api/v1/courses/{self.course.id}/'

    def get(self, user, url, code=200):
        self.client.force_authenticate(user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, code, (url, response.content[:200]))
        return response.json() if code == 200 else None

    def as_teacher(self, method, url, data=None, user=None, **extra):
        self.client.force_authenticate(user or self.teacher)
        return getattr(self.client, method)(url, data, **({'format': 'json'} | extra))

    def test_group_edit_is_saved_and_seen_by_the_student(self):
        response = self.as_teacher('patch', self.url, {'title': 'Geometriya', 'description': 'Yangi', 'monthly_fee': 300000})
        self.assertEqual(response.status_code, 200, response.content)
        self.course.refresh_from_db()
        self.assertEqual((self.course.title, self.course.description, self.course.monthly_fee), ('Geometriya', 'Yangi', 300000))
        self.assertEqual(self.get(self.student, self.url)['title'], 'Geometriya')
        self.assertEqual(self.get(self.student, f'/api/v1/chat/rooms/{self.room.id}/')['title'], 'Geometriya')

    def test_other_teacher_cannot_edit_or_delete_the_group(self):
        for method in ('patch', 'delete'):
            self.assertIn(self.as_teacher(method, self.url, {'title': 'X'}, user=self.stranger).status_code, (403, 404))
        self.course.refresh_from_db()
        self.assertEqual((self.course.title, self.course.is_deleted), ('Algebra', False))

    def test_deleted_group_is_gone_everywhere(self):
        Lesson.objects.create(course=self.course, starts_at=timezone.now() + timezone.timedelta(days=1), duration_min=45)
        self.assertEqual(self.as_teacher('delete', self.url).status_code, 204)
        self.assertTrue(Course.all_objects.get(pk=self.course.pk).is_deleted)
        self.assertFalse(Enrollment.objects.filter(course=self.course).exists())
        self.assertTrue(EnrollmentHistory.objects.filter(course=self.course, student=self.student).exists())
        for user in (self.teacher, self.student):
            self.get(user, self.url, 404)
            self.assertIn(self.client.get(f'/api/v1/chat/rooms/{self.room.id}/').status_code, (403, 404))
            for url in ('/api/v1/courses/', '/api/v1/lessons/', '/api/v1/chat/rooms/'):
                self.assertEqual(self.get(user, url)['results'], [], url)
            self.assertEqual(self.get(user, '/api/v1/materials/courses/'), [])

    def test_channel_edit_and_delete_are_saved(self):
        room = ChatRoom.objects.create(kind='channel', teacher=self.teacher, title='Eski')
        RoomMember.objects.create(room=room, user=self.student)
        url = f'/api/v1/chat/channels/{room.id}/'
        self.assertEqual(self.as_teacher('patch', url, {'title': 'Yangi', 'description': 'D'}).status_code, 200)
        room.refresh_from_db()
        self.assertEqual((room.title, room.description), ('Yangi', 'D'))
        self.assertEqual(self.get(self.student, f'/api/v1/chat/rooms/{room.id}/')['title'], 'Yangi')
        self.assertEqual(self.as_teacher('delete', url, user=self.stranger).status_code, 403)
        self.assertEqual(self.as_teacher('delete', url).status_code, 204)
        self.assertFalse(ChatRoom.objects.filter(pk=room.pk).exists())
        self.assertFalse(RoomMember.objects.filter(room_id=room.pk).exists())

    def test_group_picture_is_the_same_on_every_screen(self):
        buffer = BytesIO()
        Image.new('RGB', (40, 40), 'red').save(buffer, 'PNG')
        picture = SimpleUploadedFile('a.png', buffer.getvalue(), content_type='image/png')
        self.assertEqual(self.as_teacher('patch', self.url, {'avatar': picture}, format='multipart').status_code, 200)
        for user in (self.teacher, self.student):
            urls = {
                'guruh': self.get(user, self.url)['avatar'],
                'guruhlar': self.get(user, '/api/v1/courses/')['results'][0]['avatar'],
                'chat': self.get(user, f'/api/v1/chat/rooms/{self.room.id}/')['image'],
                'chatlar': next(r for r in self.get(user, '/api/v1/chat/rooms/')['results'] if r['id'] == str(self.room.id))['image'],
            }
            self.assertTrue(urls['guruh'])
            self.assertEqual(len(set(urls.values())), 1, urls)

    def test_picture_changed_in_the_chat_changes_the_group_too(self):
        buffer = BytesIO()
        Image.new('RGB', (40, 40), 'blue').save(buffer, 'PNG')
        picture = SimpleUploadedFile('b.png', buffer.getvalue(), content_type='image/png')
        response = self.as_teacher('post', f'/api/v1/chat/rooms/{self.room.id}/image/', {'image': picture}, format='multipart')
        self.assertIn(response.status_code, (200, 201), response.content)
        self.assertEqual(
            self.get(self.student, self.url)['avatar'], self.get(self.student, f'/api/v1/chat/rooms/{self.room.id}/')['image'])

    def test_voice_message_is_stored_with_its_file_and_length(self):
        sound = SimpleUploadedFile('ovoz.m4a', b'\x00\x00\x00\x18ftypM4A ' + b'0' * 200, content_type='audio/mp4')
        response = self.as_teacher('post', f'/api/v1/chat/rooms/{self.room.id}/messages/', {
            'file': sound, 'message_type': 'voice', 'duration': 7}, format='multipart')
        self.assertEqual(response.status_code, 201, response.content)
        message = Message.objects.get(pk=response.json()['id'])
        self.assertEqual((message.message_type, message.duration, message.file.size), ('voice', 7, 212))
        self.client.force_authenticate(self.student)
        body = self.client.get(f"/api/v1/chat/files/{message.id}/")
        self.assertEqual((body.status_code, len(b''.join(body.streaming_content))), (200, 212))

    def test_student_sees_own_exits_from_the_lesson(self):
        lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), duration_min=45, status='finished')
        Attendance.objects.create(lesson=lesson, student=self.student, joined_at=timezone.now())
        for kind in ('exit', 'return', 'exit'):
            FocusEvent.objects.create(lesson=lesson, student=self.student, kind=kind)
        row = self.get(self.student, f'/api/v1/attendance/?lesson={lesson.id}')['results'][0]
        self.assertEqual(row['focus_exits'], 2)
