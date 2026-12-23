"""Guruh o'chirilganda boshqa chatga uzatilgan fayl yo'qolmasin: uzatilgan xabar asl faylning o'zini ko'rsatadi."""
import shutil
import tempfile
from unittest import mock

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.chat import services as chat_services
from apps.chat.models import ChatRoom, Message, MessageAttachment

from . import services
from .models import Course

MEDIA = tempfile.mkdtemp(prefix='yolup-test-media-')


@override_settings(MEDIA_ROOT=MEDIA)
class DeleteCourseFileTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.teacher = User.objects.create_user('df_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('df_s', password='x', role=User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        room = chat_services.ensure_course_room(self.course)
        direct = ChatRoom.objects.create(
            kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student, direct_status=ChatRoom.DirectStatus.ACTIVE)
        self.shared = self.message(room, 'uzatilgan.pdf')
        extra = MessageAttachment.objects.create(message=self.shared, file=SimpleUploadedFile('ilova.pdf', b'2'), name='ilova.pdf', order=0)
        own = self.message(room, 'faqat-guruhda.pdf')
        chat_services.forward_messages(user=self.teacher, room_id=direct.id, message_ids=[str(self.shared.id)])
        self.forwarded = [self.shared.file.name, extra.file.name]
        self.own = own.file.name

    def message(self, room, name):
        return Message.objects.create(
            room=room, sender=self.teacher, message_type=Message.Type.FILE, file=SimpleUploadedFile(name, b'1'), file_name=name)

    def test_only_files_nobody_else_shows_are_removed(self):
        with self.captureOnCommitCallbacks(execute=True):
            services.delete_course(teacher=self.teacher, course=self.course)
        for name in self.forwarded:
            self.assertTrue(default_storage.exists(name), name)
        self.assertFalse(default_storage.exists(self.own))

    def test_files_survive_when_the_deletion_fails(self):
        with self.captureOnCommitCallbacks(execute=True), \
                mock.patch.object(services.audit, 'record', side_effect=RuntimeError('boom')), self.assertRaises(RuntimeError):
            services.delete_course(teacher=self.teacher, course=self.course)
        self.assertTrue(default_storage.exists(self.own))
