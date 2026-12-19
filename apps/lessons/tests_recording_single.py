"""Bitta dars — bitta yozuv va guruhda bitta xabar (2026-12-19)."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from apps.chat.models import Message
from apps.live import services as live_services

from . import services
from .models import Lesson, LessonRecording
from .tests_recording_gate import GateBase
from .tests_recording_recovery import RecordingBase


class OneRecordingTests(RecordingBase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch('apps.live.services._merge_executor.submit')
        self.submit = patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, path, body=None):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api(self.teacher).post(f'/api/v1/lessons/{self.lesson.id}/{path}/', body or {}, format='json')
        self.assertIn(r.status_code, (200, 204), r.content)

    def upload(self, session):
        for kind in ('video', 'audio'):
            self.assertEqual(self.send(kind, session.encode(), session=session, index=0).status_code, 204)

    def finalize(self):
        self.post('recording/video/finalize')
        self.post('recording/audio/finalize')

    def row(self):
        return LessonRecording.objects.get(lesson=self.lesson)

    def test_stopping_the_screen_mid_lesson_does_not_split_the_recording(self):
        self.upload('one')
        self.finalize()  # ekran ulashish to'xtadi, dars davom etyapti
        self.assertEqual((self.submit.call_count, self.row().status), (0, 'recording'))
        self.upload('two')
        self.assertEqual((self.row().video_ready_at, self.row().audio_finalized_at), (None, None))
        self.post('finish')
        self.assertEqual(self.submit.call_count, 0)  # ikkinchi qism hali yakunlanmagan
        self.finalize()
        self.assertEqual((self.submit.call_count, self.row().status), (1, 'merging'))
        self.assertEqual(self.raw('video'), b'onetwo')
        self.assertEqual(len(self.row().video_sessions), 2)

    def test_finalized_before_finish_is_merged_when_the_lesson_ends(self):
        self.upload('one')
        self.finalize()
        self.post('finish')
        self.assertEqual((self.submit.call_count, self.row().status), (1, 'merging'))

    def test_the_media_server_picks_it_up_after_a_minute(self):
        self.upload('one')
        self.finalize()
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.FINISHED)  # darsni boshqa server tugatdi
        with mock.patch('apps.live.services._merge_recording') as merge:
            self.assertEqual(live_services.recover_recordings()['merged'], 0)
            self.assertEqual(live_services.recover_recordings(now=timezone.now() + timedelta(minutes=2))['merged'], 1)
        merge.assert_called_once()


class OneMessageTests(GateBase):
    def share(self, recording):
        with self.captureOnCommitCallbacks(execute=True):
            return services.share_recording(teacher=self.teacher, lesson=recording.lesson)

    def test_share_after_the_automatic_message_does_not_send_a_second_one(self):
        recording = self.recording('done.mp4')
        self.ready(recording)
        first = Message.objects.get(system_key='recording_ready')
        self.assertEqual((self.share(recording).pk, self.share(recording).pk, self.announcements()), (first.pk, first.pk, 1))
        Message.objects.filter(pk=first.pk).update(deleted_at=timezone.now())  # o'chirilgan bo'lsa qayta yuborish mumkin
        self.assertNotEqual(self.share(recording).pk, first.pk)

    def test_the_automatic_message_does_not_repeat_a_manual_one(self):
        recording = self.recording('done.mp4')
        self.share(recording)
        self.ready(recording)
        self.assertEqual(self.announcements(), 1)
