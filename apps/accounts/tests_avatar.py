"""Profil rasmi: o'quvchi yuklaydi, almashtiradi, o'chiradi; rasm manzili boshqalarning ekranida ham to'liq keladi."""
import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import ParentChildLink, User
from apps.chat import realtime
from apps.chat import services as chat_services
from apps.chat.models import ChatRoom
from apps.lessons.models import Course, Enrollment

MEDIA = tempfile.mkdtemp()
HOST = 'https://api.example.uz'
ME, AVATAR = '/api/v1/auth/me/', '/api/v1/auth/me/avatar/'


def picture(fmt='PNG', name='a.png', **extra):
    buffer = io.BytesIO()
    Image.new('RGB', (20, 20), 'red').save(buffer, format=fmt, **extra)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


@override_settings(MEDIA_ROOT=MEDIA, MEDIA_URL=f'{HOST}/media/')
class AvatarTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.teacher = User.objects.create_user('av_t', password='x', role='teacher')
        self.student = User.objects.create_user('av_s', password='x', role='student')
        self.parent = User.objects.create_user('av_p', password='x', role='parent')

    def api(self, user):
        api = APIClient()
        api.force_authenticate(user)
        return api

    def test_every_role_uploads_replaces_and_removes_the_picture(self):
        for user in (self.student, self.teacher, self.parent):
            api = self.api(user)
            for send, path, field in ((api.post, AVATAR, 'avatar'), (api.put, AVATAR, 'image'), (api.patch, ME, 'avatar')):
                response = send(path, {field: picture()}, format='multipart')
                self.assertEqual(response.status_code, 200, response.content)
                self.assertTrue(response.json()['avatar'].startswith(f'{HOST}/media/avatars/'), response.json()['avatar'])
            self.assertEqual(api.delete(AVATAR).status_code, 204)
            self.assertIsNone(api.get(ME).json()['avatar'])

    def test_phone_camera_jpeg_is_accepted_and_bad_files_are_refused(self):
        api = self.api(self.student)
        mpo = picture('MPO', 'IMG_1.jpg', save_all=True, append_images=[Image.new('RGB', (20, 20), 'blue')])
        self.assertEqual(api.post(AVATAR, {'avatar': mpo}, format='multipart').status_code, 200)
        big = picture()
        big = SimpleUploadedFile('b.png', big.read() + b'0' * (10 * 1024 * 1024), content_type='image/png')
        for bad in (picture('GIF', 'a.gif'), SimpleUploadedFile('a.png', b'matn', content_type='image/png'), big):
            self.assertEqual(api.post(AVATAR, {'avatar': bad}, format='multipart').status_code, 400)
        self.assertEqual(api.post(AVATAR, {}, format='multipart').status_code, 400)

    def test_student_edits_the_profile(self):
        data = {'first_name': 'Ali', 'last_name': 'Valiyev', 'city': 'Toshkent', 'bio': 'Salom', 'grade': '7-sinf', 'birth_date': '2012-05-01'}
        for fmt in ('json', 'multipart'):
            response = self.api(self.student).patch(ME, data, format=fmt)
            self.assertEqual(response.status_code, 200, response.content)
            body = response.json()
            self.assertEqual({key: body[key] for key in data}, data)
            self.assertTrue(body['notify_messages'])  # multipart'da yuborilmagan bayroq o'zgarmaydi

    def test_the_picture_url_is_absolute_where_there_is_no_request(self):
        """Regressiya: chat xabari, bildirishnoma va ro'yxatlarda `/media/...` (domensiz) qaytib, rasm ochilmasdi."""
        self.api(self.student).post(AVATAR, {'avatar': picture()}, format='multipart')
        self.student.refresh_from_db()
        course = Course.objects.create(teacher=self.teacher, title='K')
        room = chat_services.ensure_course_room(course)
        Enrollment.objects.create(course=course, student=self.student)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status='approved')
        message = chat_services.send_message(user=self.student, room_id=room.id, text="salom")
        message = message[0] if isinstance(message, tuple) else message
        url = f'{HOST}/media/avatars/'
        self.assertTrue(realtime.message_payload(message)['sender']['avatar'].startswith(url))  # WebSocket
        direct = ChatRoom.objects.create(kind='direct', teacher=self.teacher, student=self.student)
        api = self.api(self.teacher)
        self.assertTrue(api.get(f'/api/v1/chat/rooms/{direct.id}/').json()['other_user']['avatar'].startswith(url))
        self.assertTrue(api.get(f'/api/v1/courses/{course.id}/students/?with_presence=1').json()[0]['avatar'].startswith(url))
        overview = api.get(f'/api/v1/analytics/teacher/students/{self.student.id}/').json()
        self.assertTrue(overview['student']['avatar'].startswith(url))
        children = self.api(self.parent).get('/api/v1/auth/links/').json()
        self.assertIn(url, str(children))
