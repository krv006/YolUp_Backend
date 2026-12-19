"""Guruh, klub va kanal rasmi ro'yxatda ham, ichkari (detail) javobida ham bir xil keladi."""
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.lessons import clubs
from apps.lessons.models import Course, Enrollment

from . import channel_service, services
from .tests import make_image
from .tests_list_realtime import make

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class ImageEverywhereTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.teacher, self.student = make('ie_t', User.Role.TEACHER), make('ie_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Guruh')
        services.ensure_course_room(self.course)
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)

    def api(self, user):
        api = APIClient()
        api.force_authenticate(user)
        return api

    def upload(self, path, field='image', method='post'):
        file = SimpleUploadedFile('a.png', make_image().read(), content_type='image/png')
        response = getattr(self.api(self.teacher), method)(path, {field: file}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)
        url = response.json()[field]
        self.assertTrue(url.startswith('http'))
        return url

    def check(self, url, room_id, lists=(), details=()):
        """`lists`/`details`: (yo'l, id) — kurs/klub obyektlari (`avatar`); chat xonasi (`image`) doim tekshiriladi."""
        for user in (self.teacher, self.student):
            api = self.api(user)
            rooms = {r['id']: r for r in api.get('/api/v1/chat/rooms/').json()['results']}
            self.assertEqual(rooms[str(room_id)]['image'], url)
            self.assertEqual(api.get(f'/api/v1/chat/rooms/{room_id}/').json()['image'], url)
            for path, pk in lists:
                rows = api.get(path).json()
                rows = rows['results'] if isinstance(rows, dict) else rows
                self.assertEqual({r['id']: r for r in rows}[str(pk)]['avatar'], url, path)
            for path in details:
                self.assertEqual(api.get(path).json()['avatar'], url, path)

    def test_group_image_set_from_chat_or_from_the_course(self):
        pk, room_id = self.course.id, self.course.chat_room.id
        detail = f'/api/v1/courses/{pk}/'
        self.check(self.upload(f'/api/v1/chat/rooms/{room_id}/image/'), room_id, [('/api/v1/courses/', pk)], [detail])
        self.check(self.upload(detail, 'avatar', 'patch'), room_id, [('/api/v1/courses/', pk)], [detail])

    def test_club_image(self):
        club = clubs.create_club(teacher=self.teacher, title='B1', course_ids=[str(self.course.id)])
        room_id = club.chat_room.id
        self.check(
            self.upload(f'/api/v1/chat/rooms/{room_id}/image/'), room_id,
            [('/api/v1/clubs/', club.id)], [f'/api/v1/clubs/{club.id}/', f'/api/v1/courses/{club.id}/'],
        )

    def test_channel_image(self):
        room = channel_service.create_channel(teacher=self.teacher, title='K', student_ids=[str(self.student.id)])
        self.check(self.upload(f'/api/v1/chat/channels/{room.id}/image/'), room.id)
