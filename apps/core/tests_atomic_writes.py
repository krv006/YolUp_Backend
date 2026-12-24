"""Bir nechta yozuvdan iborat amallar yarim holatda qolmaydi: o'rtada xato chiqsa hech narsa saqlanmaydi."""
from datetime import timedelta
from unittest.mock import patch

from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.board import services as board_services
from apps.board import tests as board_tests
from apps.chat import services as chat_services
from apps.chat.models import Message
from apps.homework import services as homework_services
from apps.homework.models import Assignment, AssignmentQuestion, Submission
from apps.lessons.models import Course, Enrollment, Lesson
from apps.quizzes import tests_groups
from apps.quizzes.models import QuestionGroup, Quiz


class AtomicWriteTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('aw_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('aw_s', password='x', role=User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        self.room = chat_services.ensure_course_room(self.course)

    def api(self, user):
        client = APIClient()
        client.force_authenticate(user)
        client.raise_request_exception = False
        return client

    def test_forward_copies_nothing_when_one_message_cannot_be_forwarded(self):
        other = Course.objects.create(teacher=self.teacher, title='B', subject='math')
        target = chat_services.ensure_course_room(other)
        good = Message.objects.create(room=self.room, sender=self.teacher, text='1')
        system = Message.objects.create(room=self.room, sender=self.teacher, text='2', kind=Message.Kind.SYSTEM)
        response = self.api(self.teacher).post(
            f'/api/v1/chat/rooms/{target.pk}/forward/', {'message_ids': [str(good.pk), str(system.pk)]}, format='json')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(Message.objects.filter(room=target).count(), 0)

    def test_answers_are_saved_together_with_the_submission(self):
        assignment = Assignment.objects.create(course=self.course, title='V', published_at=timezone.now())
        question = AssignmentQuestion.objects.create(assignment=assignment, type='text', text='?', points=2)
        answers = [{'question_id': str(question.pk), 'answer': 'javob'}]
        with patch('apps.homework.questions.save_answers', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                homework_services.submit(student=self.student, assignment_id=assignment.pk, upload=None, answers=answers)
        # aks holda javobsiz "topshirilgan" qator qolib, o'quvchi qayta topshira olmasdi
        self.assertFalse(Submission.objects.exists())

    def test_failed_assignment_card_leaves_no_message(self):
        assignment = Assignment.objects.create(course=self.course, title='V', published_at=timezone.now())
        before = Message.objects.count()
        with patch('apps.chat.models.ChatRoom.save', side_effect=RuntimeError):
            self.assertIsNone(chat_services.post_assignment_card(assignment))
        self.assertEqual(Message.objects.count(), before)

    def test_series_with_a_quiz_is_created_together(self):
        quiz = Quiz.objects.create(course=self.course, title='T')
        starts = (timezone.localtime() + timedelta(days=2)).replace(hour=10)  # yarim tun yaqinida yiqilmasin
        with patch('apps.lessons.services.update_lesson_quiz', side_effect=RuntimeError):
            response = self.api(self.teacher).post('/api/v1/lessons/', {
                'course': str(self.course.pk), 'starts_at': starts.isoformat(), 'quiz': str(quiz.pk),
                'recurrence': {'freq': 'weekly', 'weeks': 2, 'weekdays': [starts.weekday()]},
            }, format='json')
        self.assertEqual(response.status_code, 500, response.content)
        self.assertEqual(Lesson.objects.count(), 0)


class BoardMessageAtomicTests(TestCase):
    setUp, api, url = board_tests.BoardTests.setUp, board_tests.BoardTests.api, board_tests.BoardTests.url

    def test_manual_board_send_leaves_no_message_without_its_attachment(self):
        self.api(self.teacher).post(self.url('stroke/'), {'sheet': 0, 'stroke': board_tests.STROKE}, format='json')
        before = Message.objects.count()
        with patch('apps.chat.models.MessageAttachment.objects.create', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                board_services.send_to_chat(teacher=self.teacher, lesson_id=self.lesson.pk)
        self.assertEqual(Message.objects.count(), before)


class GroupAudioReplaceTests(TestCase):
    """Audio almashtirishda yangisi saqlanmasa, eskisi joyida qoladi."""

    def setUp(self):
        self.helper = tests_groups.GroupTestBase('setUp')
        self.helper.client = APIClient()
        self.helper.setUp()
        self.addCleanup(self.helper.doCleanups)

    def test_old_audio_survives_a_failed_replacement(self):
        body = self.helper.create_grouped()
        group_id = body['groups'][0]['id']
        self.assertEqual(self.helper.upload(body['id'], group_id).status_code, 200)
        group = QuestionGroup.objects.get(pk=group_id)
        storage, name = group.audio.storage, group.audio.name
        self.helper.client.raise_request_exception = False
        with patch.object(FileSystemStorage, '_save', side_effect=OSError('disk full')):
            self.helper.upload(body['id'], group_id, SimpleUploadedFile('new.mp3', b'1', content_type='audio/mpeg'))
        group.refresh_from_db()
        self.assertEqual((group.audio.name, storage.exists(name)), (name, True))
