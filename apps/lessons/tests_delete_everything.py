"""Guruh, klub va kanal o'chirilganda ularning fayllari ham ketadi; chatni yashirish esa hech narsani o'chirmaydi."""
import shutil
import tempfile
from unittest import mock

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.chat import services as chat_services
from apps.chat.models import ChatRoom, Message
from apps.materials.models import Material

from . import services
from .models import Course, Enrollment


class DeleteEverythingTests(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp(prefix='yolup-test-media-')
        self.addCleanup(shutil.rmtree, media, True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.teacher = User.objects.create_user('de_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.other = User.objects.create_user('de_t2', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('de_s', password='x', role=User.Role.STUDENT)

    def api(self, user=None):
        client = APIClient()
        client.force_authenticate(user or self.teacher)
        return client

    def course(self, kind=Course.Kind.GROUP, title='Bio'):
        course = Course.objects.create(teacher=self.teacher, title=title, subject='bio', kind=kind)
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        return course, chat_services.ensure_course_room(course)

    def material(self, course):
        return Material.objects.create(
            course=course, uploaded_by=self.teacher, title='Kitob', original_name='kitob.pdf', size=1, kind='pdf',
            file=SimpleUploadedFile('kitob.pdf', b'1'))

    def folders(self, user=None):
        return [row['title'] for row in self.api(user).get('/api/v1/materials/courses/').data]

    def test_deleted_group_and_club_leave_materials_with_their_files(self):
        for kind, url in ((Course.Kind.GROUP, 'courses'), (Course.Kind.CLUB, 'clubs')):
            with self.subTest(kind=kind):
                course, _room = self.course(kind)
                kept_course, _room = self.course(title='Qoladi')
                material, kept = self.material(course), self.material(kept_course)
                with self.captureOnCommitCallbacks(execute=True):
                    response = self.api().delete(f'/api/v1/{url}/{course.id}/')
                self.assertEqual(response.status_code, 204)
                self.assertNotIn('Bio', self.folders())
                self.assertFalse(Material.objects.filter(pk=material.pk).exists())
                self.assertFalse(default_storage.exists(material.file.name))
                self.assertTrue(default_storage.exists(kept.file.name))
                kept_course.delete()

    def test_material_files_survive_when_the_deletion_fails(self):
        course, _room = self.course()
        material = self.material(course)
        with self.captureOnCommitCallbacks(execute=True), \
                mock.patch.object(services.audit, 'record', side_effect=RuntimeError('boom')), self.assertRaises(RuntimeError):
            services.delete_course(teacher=self.teacher, course=course)
        self.assertTrue(Material.objects.filter(pk=material.pk).exists())
        self.assertTrue(default_storage.exists(material.file.name))

    def test_material_of_an_already_deleted_group_does_not_open(self):
        course, _room = self.course()
        material = self.material(course)
        course.delete()  # avval o'chirilgan guruh: material yozuvi bazada qolgan
        self.assertEqual(self.api().get(f'/api/v1/materials/{material.id}/file/').status_code, 404)

    def test_deleted_channel_removes_only_files_nobody_else_shows(self):
        channel = ChatRoom.objects.create(kind=ChatRoom.Kind.CHANNEL, teacher=self.teacher, title='Kanal')
        _course, room = self.course()
        own, shared = (Message.objects.create(
            room=channel, sender=self.teacher, message_type=Message.Type.FILE, file=SimpleUploadedFile(name, b'1'), file_name=name)
            for name in ('faqat-kanalda.pdf', 'uzatilgan.pdf'))
        chat_services.forward_messages(user=self.teacher, room_id=room.id, message_ids=[str(shared.id)])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.api().delete(f'/api/v1/chat/channels/{channel.id}/').status_code, 204)
        self.assertFalse(default_storage.exists(own.file.name))
        self.assertTrue(default_storage.exists(shared.file.name))

    def test_hiding_the_chat_does_not_delete_the_group(self):
        course, room = self.course()
        self.assertEqual(self.api().delete(f'/api/v1/chat/rooms/{room.id}/leave/').status_code, 204)
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())
        self.assertIn('Bio', self.folders())

    def test_only_the_owner_may_delete_the_room(self):
        _course, room = self.course()
        channel = ChatRoom.objects.create(kind=ChatRoom.Kind.CHANNEL, teacher=self.teacher, title='Kanal')
        direct = ChatRoom.objects.create(
            kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student, direct_status=ChatRoom.DirectStatus.ACTIVE)

        def flags(user):
            data = self.api(user).get('/api/v1/chat/rooms/').data
            rows = data['results'] if isinstance(data, dict) else data
            return {row['id']: row['capabilities']['delete_room'] for row in rows}

        self.assertEqual(flags(self.teacher), {str(room.id): True, str(channel.id): True, str(direct.id): False})
        self.assertEqual(flags(self.student), {str(room.id): False, str(direct.id): False})
