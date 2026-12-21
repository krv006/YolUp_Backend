"""Backend auditi (2026-12-22): jonli xona amallari faqat jonli darsda va faqat unda o'qiydigan o'quvchi uchun."""
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.lessons.models import CameraRequest, Course, Enrollment, FocusAlert, FocusEvent, Lesson, LessonBan, MicRequest
from apps.notifications.models import NotificationRecipient

from . import services


def make(username, role, **extra):
    return User.objects.create_user(username, password='x', role=role, is_approved=True, **extra)


@override_settings(LIVEKIT_API_KEY='k', LIVEKIT_API_SECRET='s' * 32, LIVEKIT_URL='ws://127.0.0.1:1')
class LiveBase(APITestCase):
    def setUp(self):
        self.teacher, self.student = make('t', User.Role.TEACHER), make('s', User.Role.STUDENT)
        self.outsider, self.parent = make('o', User.Role.STUDENT), make('p', User.Role.PARENT)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        self.course = Course.objects.create(teacher=self.teacher, title='A')
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(
            course=self.course, title='D', starts_at=timezone.now(), status=Lesson.Status.LIVE, room_name='r')

    def post(self, user, path, **body):
        client = APIClient()
        client.force_authenticate(user)
        return client.post(f'/api/v1/live/{path}/', {'lesson_id': str(self.lesson.id), **body}, format='json')

    def status(self, value):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=value)


class FocusTests(LiveBase):
    def exits(self, user, times=1):
        for _attempt in range(times):
            response = self.post(user, 'focus', kind='exit')
        return response

    def test_a_student_of_another_group_cannot_write_to_the_journal(self):
        self.assertEqual(self.exits(self.outsider).status_code, 403)
        self.assertFalse(FocusEvent.objects.exists())

    def test_leaving_the_page_after_the_lesson_does_not_alarm_parents(self):
        for value in (Lesson.Status.FINISHED, Lesson.Status.SCHEDULED):
            self.status(value)
            response = self.exits(self.student, 12)
            self.assertEqual((response.status_code, response.data['parent_notified']), (200, False))
        self.assertFalse(FocusEvent.objects.exists() or FocusAlert.objects.exists())

    def test_during_the_lesson_it_still_works(self):
        self.assertTrue(self.exits(self.student, 12).data['parent_notified'])


class RequestTests(LiveBase):
    def test_microphone_and_camera_are_asked_only_in_a_live_lesson(self):
        for path, model in (('request-mic', MicRequest), ('request-camera', CameraRequest)):
            self.status(Lesson.Status.FINISHED)
            self.assertEqual(self.post(self.student, path).status_code, 400)
            self.status(Lesson.Status.LIVE)
            self.assertEqual(self.post(self.student, path).status_code, 200)
            self.assertEqual(model.objects.count(), 1)

    def test_a_banned_student_cannot_ask(self):
        LessonBan.objects.create(lesson=self.lesson, student=self.student, banned_by=self.teacher)
        self.assertEqual(self.post(self.student, 'request-mic').status_code, 403)
        self.assertEqual(self.post(self.student, 'request-camera').status_code, 403)

    def test_granting_to_someone_who_is_not_in_the_room_is_explained(self):
        MicRequest.objects.create(lesson=self.lesson, student=self.student)
        sid = str(self.student.id)
        for path, body in (('grant-mic', {'student_id': sid}), ('grant-camera', {'student_id': sid}), ('allow-share', {'identity': f'user-{sid}'})):
            response = self.post(self.teacher, path, **body)
            self.assertEqual(response.status_code, 400, (path, response.content))
        self.assertTrue(MicRequest.objects.exists())  # so'rov yo'qolmaydi: o'quvchi qaytib kirsa ruxsat berish mumkin


class InviteTests(LiveBase):
    def test_nobody_is_called_to_a_lesson_that_is_not_live(self):
        for value in (Lesson.Status.SCHEDULED, Lesson.Status.FINISHED, Lesson.Status.CANCELLED):
            self.status(value)
            self.assertEqual(self.post(self.teacher, 'invite').status_code, 400)

    def test_banned_and_inactive_students_are_skipped(self):
        gone, banned = make('g', User.Role.STUDENT, is_active=False), make('b', User.Role.STUDENT)
        for user in (gone, banned):
            Enrollment.objects.create(course=self.course, student=user, status=Enrollment.Status.APPROVED)
        LessonBan.objects.create(lesson=self.lesson, student=banned, banned_by=self.teacher)
        self.assertEqual(self.post(self.teacher, 'invite').data, {'invited': 1})
        self.assertEqual(
            list(NotificationRecipient.objects.filter(notification__kind='lesson_invite').values_list('user', flat=True)), [self.student.pk])


class RoomTokenTests(LiveBase):
    def test_two_simultaneous_starts_announce_the_lesson_once(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.SCHEDULED, starts_at=timezone.now() + timedelta(minutes=1))
        real = services._token_ttl

        def second_tab_first(lesson):  # birinchi so'rov tokenni tayyorlayotganda ikkinchisi darsni boshlab bo'ldi
            with patch('apps.live.services._token_ttl', real):
                services.issue_room_token(user=self.teacher, lesson_id=self.lesson.id)
            return real(lesson)
        with self.captureOnCommitCallbacks(execute=True), patch('apps.live.services._token_ttl', second_tab_first):
            services.issue_room_token(user=self.teacher, lesson_id=self.lesson.id)
        self.assertEqual(NotificationRecipient.objects.filter(user=self.student, notification__kind='lesson.started').count(), 1)
        self.assertEqual(Lesson.objects.get(pk=self.lesson.pk).status, Lesson.Status.LIVE)


class UnenrollTests(LiveBase):
    def test_a_student_removed_from_the_group_leaves_the_live_room(self):
        client = APIClient()
        client.force_authenticate(self.teacher)
        with patch('apps.live.services._remove_from_room', return_value=True) as remove, self.captureOnCommitCallbacks(execute=True):
            from apps.lessons import services as lessons
            lessons.unenroll(course_id=self.course.id, by_user=self.teacher, student_id=str(self.student.id))
        self.assertEqual([(c.args[0].pk, str(c.args[1])) for c in remove.call_args_list], [(self.lesson.pk, str(self.student.id))])
