"""`seed_fake`: uchala rolda ekranlar to'ladi, mavjud hisob va haqiqiy ma'lumotga tegilmaydi."""
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import ParentChildLink, User
from apps.chat.models import ChatRoom, Message
from apps.lessons.models import Course, Enrollment, Lesson
from apps.notifications.models import Notification


def seed(*args):
    out = StringIO()
    call_command('seed_fake', *args, stdout=out)
    return out.getvalue()


def user(username, role, password='Asl-Parol-77'):
    account = User(username=username, role=role, first_name='Asl')
    account.set_password(password)
    account.save()
    return account


class SeedFakeTests(TestCase):
    def get(self, username, path):
        api = APIClient()
        api.force_authenticate(User.objects.get(username=username))
        response = api.get(f'/api/v1/{path}')
        self.assertEqual(response.status_code, 200, (path, response.content[:300]))
        body = response.json()
        return body['results'] if isinstance(body, dict) and 'results' in body else body

    def test_every_role_sees_data_on_its_screens(self):
        with mock.patch('apps.notifications.services.send_notification') as sent:
            seed()
        sent.assert_not_called()  # haqiqiy odamlarga push/email ketmaydi
        for name in ('teacher', 'student', 'perents'):
            for path in ('courses/', 'lessons/', 'chat/rooms/', 'notifications/', 'homework/assignments/', 'quizzes/'):
                with self.subTest(user=name, path=path):
                    self.assertTrue(self.get(name, path))
        self.assertTrue(self.get('teacher', 'analytics/teacher/overview/'))
        self.assertEqual(len(self.get('teacher', 'clubs/')), 1)
        # LiveKit xonasi yo'q "jonli" dars yaratilmaydi
        self.assertEqual(set(Lesson.objects.values_list('status', flat=True)), {'finished', 'scheduled'})

    def snapshot(self):
        return (User.objects.count(), Course.all_objects.count(), Lesson.all_objects.count(), ChatRoom.objects.count(),
                Message.objects.count(), Notification.objects.count(), Enrollment.objects.count())

    def test_running_twice_does_not_duplicate(self):
        seed()
        before = self.snapshot()
        seed()
        self.assertEqual(self.snapshot(), before)

    def test_existing_accounts_and_real_data_survive_seeding_and_clearing(self):
        teacher, student, parent = user('Kamron', 'teacher'), user('ali', 'student'), user('vali', 'parent')
        bystander = user('student', 'student')  # eski buyruq shu nomdagi hisobni o'chirar edi
        course = Course.objects.create(teacher=teacher, title='Haqiqiy guruh')
        Enrollment.objects.create(course=course, student=student)
        room = ChatRoom.objects.create(kind='direct', teacher=teacher, student=student)
        message = Message.objects.create(room=room, sender=student, text='haqiqiy xabar')
        before = self.snapshot()

        output = seed('--teacher', 'kamron', '--student', 'ali', '--parent', 'vali')
        self.assertIn('Kamron', output)
        self.assertEqual(Course.objects.filter(teacher=teacher).count(), 4)
        seed('--clear', '--teacher', 'Kamron')

        self.assertEqual(self.snapshot(), before)
        self.assertFalse(ParentChildLink.objects.exists())
        for account in (teacher, student, parent, bystander):
            account.refresh_from_db()
            self.assertTrue(account.check_password('Asl-Parol-77'))
            self.assertEqual(account.first_name, 'Asl')
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())
        self.assertTrue(Message.objects.filter(pk=message.pk).exists())

    def test_wrong_role_or_declined_link_changes_nothing(self):
        student, parent = user('student', 'student'), user('perents', 'parent')
        user('teacher', 'teacher')
        before = self.snapshot()
        with self.assertRaises(CommandError):
            seed('--teacher', 'student')
        ParentChildLink.objects.create(parent=parent, student=student, status='declined')
        with self.assertRaises(CommandError):
            seed()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(ParentChildLink.objects.get().status, 'declined')
