"""Tashkilotchi (2026-12-06): o'qituvchi jonli darsdan chiqib ketayotib boshqarishni o'quvchiga topshiradi va qaytib kirib
huquqlarni qaytarib oladi."""
from unittest import mock

from livekit.protocol.models import TrackSource

from apps.lessons.models import Lesson, LessonBan

from .tests_media_control import MediaBase, fake_livekit

TEACHER_SOURCES = {TrackSource.CAMERA, TrackSource.MICROPHONE, TrackSource.SCREEN_SHARE, TrackSource.SCREEN_SHARE_AUDIO}


class HostDelegateTests(MediaBase):
    def transfer(self, student, user=None, room=None):
        room = room or self.room()
        with mock.patch('apps.live.services.LiveKitAPI', fake_livekit(room)):
            return self.api(user or self.teacher).post(
                '/api/v1/live/host/transfer/', {'lesson_id': str(self.lesson.id), 'student_id': str(student.id)}, format='json',
            )

    def reclaim(self, user=None, room=None):
        with mock.patch('apps.live.services.LiveKitAPI', fake_livekit(room or self.room())):
            return self.api(user or self.teacher).post('/api/v1/live/host/reclaim/', {'lesson_id': str(self.lesson.id)}, format='json')

    def host_events(self):
        return [e for e in self.events if e['type'] == 'host_changed']

    def test_transfer_gives_teacher_sources_and_tells_the_room(self):
        room = self.room()
        resp = self.transfer(self.s2, room=room)
        host = {'id': str(self.s2.id), 'name': self.s2.username}
        self.assertEqual((resp.status_code, resp.json()), (200, {'host': host}))
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.host_delegate_id, self.s2.id)
        self.assertEqual(room.updates, [(self.uid(self.s2), TEACHER_SOURCES, True)])
        self.assertEqual(self.host_events(), [{'type': 'host_changed', 'host': host}])

    def test_token_of_delegate_and_returning_teacher(self):
        self.transfer(self.s2)
        body, video = self.claims(self.s2)
        self.assertEqual((body['is_host'], body['host']['id']), (True, str(self.s2.id)))
        self.assertFalse(video.get('roomAdmin', False))
        self.assertEqual(set(video['canPublishSources']), {'camera', 'microphone', 'screen_share', 'screen_share_audio'})
        body, _ = self.claims(self.teacher)  # o'qituvchi qaytdi — frontend "qaytarib olasizmi?" deb so'raydi
        self.assertEqual((body['is_host'], body['host']['id']), (True, str(self.s2.id)))
        body, video = self.claims(self.s1)
        self.assertEqual((body['is_host'], video.get('canPublishSources', [])), (False, []))

    def test_delegate_can_moderate_but_not_finish_or_transfer(self):
        self.transfer(self.s2)
        room = self.room()
        with mock.patch('apps.live.services.LiveKitAPI', fake_livekit(room)):
            resp = self.api(self.s2).post('/api/v1/live/mute-all/', {'lesson_id': str(self.lesson.id)}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        muted = {identity for identity, _ in room.muted}
        self.assertNotIn(self.uid(self.teacher), muted)
        self.assertNotIn(self.uid(self.s2), muted)
        self.assertIn(self.uid(self.s1), muted)
        sheet = self.api(self.s2).post(f'/api/v1/board/{self.lesson.id}/sheet/', {'title': 'B'}, format='json')
        self.assertEqual(sheet.status_code, 201, sheet.content)
        self.assertEqual(self.transfer(self.s1, user=self.s2).status_code, 403)
        self.assertEqual(self.reclaim(user=self.s2).status_code, 403)
        finish = self.api(self.s2).post(f'/api/v1/lessons/{self.lesson.id}/finish/', {}, format='json')
        self.assertIn(finish.status_code, (403, 404))

    def test_other_student_still_cannot_moderate(self):
        self.transfer(self.s2)
        with mock.patch('apps.live.services.LiveKitAPI', fake_livekit(self.room())):
            resp = self.api(self.s1).post('/api/v1/live/mute-all/', {'lesson_id': str(self.lesson.id)}, format='json')
        self.assertEqual(resp.status_code, 403)

    def test_reclaim_restores_student_rights(self):
        self.transfer(self.s2)
        room = self.room()
        resp = self.reclaim(room=room)
        self.assertEqual((resp.status_code, resp.json()), (200, {'host': None}))
        self.lesson.refresh_from_db()
        self.assertIsNone(self.lesson.host_delegate_id)
        self.assertEqual(room.updates, [(self.uid(self.s2), set(), False)])
        self.assertEqual(self.host_events()[-1], {'type': 'host_changed', 'host': None})
        with mock.patch('apps.live.services.LiveKitAPI', fake_livekit(self.room())):
            resp = self.api(self.s2).post('/api/v1/live/mute-all/', {'lesson_id': str(self.lesson.id)}, format='json')
        self.assertEqual(resp.status_code, 403)

    def test_transfer_validation(self):
        self.assertEqual(self.transfer(self.parent).status_code, 400)
        LessonBan.objects.create(lesson=self.lesson, student=self.s1, banned_by=self.teacher)
        self.assertEqual(self.transfer(self.s1).status_code, 400)
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.SCHEDULED)
        self.assertEqual(self.transfer(self.s2).status_code, 400)

    def test_transfer_works_when_livekit_is_down(self):
        with mock.patch('apps.live.services.LiveKitAPI', mock.Mock(side_effect=RuntimeError('down'))):
            resp = self.api(self.teacher).post(
                '/api/v1/live/host/transfer/', {'lesson_id': str(self.lesson.id), 'student_id': str(self.s2.id)}, format='json',
            )
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_finishing_the_lesson_clears_the_delegate(self):
        from apps.lessons.services import finish_lesson

        self.transfer(self.s2)
        self.lesson.refresh_from_db()
        with mock.patch('apps.live.services.LiveKitAPI', fake_livekit(self.room())):
            finish_lesson(teacher=self.teacher, lesson=self.lesson, post_recording=False)
        self.lesson.refresh_from_db()
        self.assertIsNone(self.lesson.host_delegate_id)


class LessonChatInMeetingTests(MediaBase):
    """Guruh chati dars ichida (2026-12-06): token javobida kursning guruh chati id si."""

    def test_token_returns_the_course_chat_room_for_teacher_and_student(self):
        from apps.chat.models import ChatRoom

        teacher_body, _ = self.claims(self.teacher)
        student_body, _ = self.claims(self.s1)
        room = ChatRoom.objects.get(kind=ChatRoom.Kind.COURSE, course=self.course)
        self.assertEqual(teacher_body['chat_room_id'], str(room.id))
        self.assertEqual(student_body['chat_room_id'], str(room.id))
        resp = self.api(self.s1).get(f'/api/v1/chat/rooms/{room.id}/messages/')
        self.assertEqual(resp.status_code, 200, resp.content)
