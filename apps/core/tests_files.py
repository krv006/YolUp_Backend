"""Diskda yo'q fayl 404 beradi (500 emas), foizli kodlangan nomlar o'qiladigan ko'rinishda saqlanadi (2026-12-22)."""
import os
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.chat.models import MessageAttachment
from apps.chat.services import ensure_course_room
from apps.homework.models import Assignment, Submission
from apps.lessons.models import Course, Enrollment
from apps.materials.models import Material


def pdf(name='a.pdf'):
    return SimpleUploadedFile(name, b'%PDF-1.4 x', content_type='application/pdf')


class StoredFileTests(APITestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.teacher = User.objects.create_user(username='f_t', password='x', role='teacher', is_approved=True)
        self.student = User.objects.create_user(username='f_s', password='x', role='student')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        self.room = ensure_course_room(self.course)
        self.client.force_authenticate(self.teacher)

    def material(self, name='a.pdf'):
        response = self.client.post('/api/v1/materials/', {'course': str(self.course.id), 'file': pdf(name)}, format='multipart')
        self.assertEqual(response.status_code, 201, response.content)
        return Material.objects.get(pk=response.json()['id'])

    def message(self, name='a.pdf'):
        response = self.client.post(f'/api/v1/chat/rooms/{self.room.id}/messages/', {'files': [pdf(name)]}, format='multipart')
        self.assertEqual(response.status_code, 201, response.content)
        return MessageAttachment.objects.get(message_id=response.json()['id'])

    def assignment(self, name='a.pdf'):
        response = self.client.post('/api/v1/homework/assignments/', {
            'course_id': str(self.course.id), 'title': 'Vazifa', 'attachment': pdf(name)}, format='multipart')
        self.assertEqual(response.status_code, 201, response.content)
        return Assignment.objects.get(pk=response.json()['id'])

    def gone(self, field_file, url):
        os.remove(field_file.path)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404, url)
        self.assertEqual(response.json()['error']['code'], 'not_found')

    def test_missing_material(self):
        row = self.material()
        self.gone(row.file, f'/api/v1/materials/{row.id}/file/')

    def test_missing_chat_attachment(self):
        row = self.message()
        self.gone(row.file, f'/api/v1/chat/attachments/{row.id}/')
        self.assertEqual(self.client.get(f'/api/v1/chat/attachments/{row.id}/', HTTP_RANGE='bytes=0-5').status_code, 404)

    def test_missing_homework_files(self):
        item = self.assignment()
        self.gone(item.attachment, f'/api/v1/homework/assignments/{item.id}/file/')
        sent = Submission.objects.create(assignment=item, student=self.student, file=pdf(), original_name='a.pdf')
        self.gone(sent.file, f'/api/v1/homework/submissions/{sent.id}/file/')

    def test_absurd_range_header_is_ignored(self):
        row = self.message()
        response = self.client.get(f'/api/v1/chat/attachments/{row.id}/', HTTP_RANGE='bytes=0-' + '9' * 5000)
        self.assertEqual(response.status_code, 200)

    def test_percent_encoded_names_are_decoded(self):
        raw, clean = 'KATALOG%201%20%D0%B0.pdf', 'KATALOG 1 а.pdf'
        material = self.material(raw)
        self.assertEqual((material.original_name, material.title), (clean, 'KATALOG 1 а'))
        self.assertEqual(self.message(raw).name, clean)
        self.assertEqual(self.assignment(raw).attachment_name, clean)

    def test_plain_percent_in_a_name_is_kept(self):
        self.assertEqual(self.material('100% natija.pdf').original_name, '100% natija.pdf')

    def test_decoded_name_cannot_carry_a_path(self):
        self.assertEqual(self.material('..%2F..%2Fetc%2Fa.pdf').original_name, 'a.pdf')
