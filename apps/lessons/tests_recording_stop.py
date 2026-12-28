"""Mobil QA (2026-12-24): to'xtatilgan yozuv "REC" bo'lib qolardi (1-band) va qancha bo'lak yetib kelmagani
mijozga aytilmasdi (4-band)."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from .models import LessonRecording
from .tests_recording_recovery import RecordingBase


class StopBase(RecordingBase):
    def setUp(self):
        super().setUp()
        self.clock = timezone.now()
        for patcher in (
            mock.patch('django.utils.timezone.now', side_effect=lambda: self.clock),
            mock.patch('apps.live.services._merge_executor.submit'),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def wait(self, **delta):
        self.clock += timedelta(**delta)

    def chunk(self, kind, index=None, session='s1', data=b'x'):
        extra = {} if index is None else {'session': session, 'index': index}
        response = self.send(kind, data, **extra)
        self.assertEqual(response.status_code, 204, response.content)

    def stop(self, *kinds):
        for kind in kinds:
            response = self.api(self.teacher).post(f'/api/v1/lessons/{self.lesson.id}/recording/{kind}/finalize/')
            self.assertEqual(response.status_code, 204, response.content)

    def badge(self) -> bool:
        """O'quvchi ko'radigan REC belgisi: ro'yxat kartasi va dars sahifasi bir xil javob berishi shart."""
        api = self.api(self.student)
        card = api.get('/api/v1/lessons/').json()['results'][0]['recording_active']
        page = api.get(f'/api/v1/lessons/{self.lesson.id}/').json()['recording_active']
        self.assertEqual(card, page)
        return page


class RecBadgeTests(StopBase):
    def test_finalizing_turns_the_badge_off_at_once(self):
        self.chunk('video', 0)
        self.chunk('audio', 0)
        self.assertTrue(self.badge())
        self.wait(seconds=20)
        self.stop('video', 'audio')
        self.assertFalse(self.badge())

    def test_a_queued_chunk_arriving_after_the_stop_keeps_the_badge_off(self):
        self.chunk('video', 0, data=b'AA')
        self.stop('video')
        self.wait(minutes=3)
        self.chunk('video', 1, data=b'BB')  # telefonda navbatda qolgan oxirgi bo'lak
        self.assertFalse(self.badge())
        self.assertEqual(self.raw('video'), b'AABB')  # bo'lakning o'zi yo'qolmaydi

    def test_recording_again_after_a_stop_turns_the_badge_on(self):
        self.chunk('video', 0)
        self.chunk('audio', 0)
        self.stop('video', 'audio')
        self.wait(minutes=2)
        self.chunk('audio', 0, session='s2')  # ikkinchi tomonning bo'lagi hali yo'lda
        self.assertTrue(self.badge())

    def test_stopping_only_the_video_leaves_the_badge_on_while_sound_is_recorded(self):
        self.chunk('video', 0)
        self.chunk('audio', 0)
        self.stop('video')
        self.assertTrue(self.badge())

    def test_old_clients_without_session_ids_are_not_hidden_by_finalize(self):
        """Sessiyasiz mijoz yozuvni qayta boshlaganini server bilolmaydi, shuning uchun `finalize` belgini o'chirmaydi."""
        self.chunk('video')
        self.stop('video')
        self.wait(minutes=1)
        self.chunk('video')
        self.assertTrue(self.badge())

    def test_a_slow_network_never_hides_the_badge(self):
        started = self.clock
        for index, lag in enumerate((60, 90, 60, 90, 75, 90)):
            self.clock = started + timedelta(seconds=60 * (index + 1) + lag)
            if index:
                self.assertTrue(self.badge())  # keyingi bo'lak kelishidan bir lahza oldin ham
            self.chunk('video', index)
            self.assertTrue(self.badge())

    def test_an_upload_falling_further_behind_is_still_shown_as_recording(self):
        """Tarmoq yozuvdan sekin: bo'laklar tobora kechikadi, lekin yozuv ketyapti. Bo'lak yoshiga qarab belgini o'chirib bo'lmaydi."""
        for index in range(10):
            self.wait(seconds=150)  # 10-bo'lak olingan paytidan 15 daqiqa keyin keladi
            self.chunk('video', index)
            self.assertTrue(self.badge())

    def test_the_server_recording_keeps_the_badge_after_the_app_finalizes(self):
        self.chunk('video', 0)
        LessonRecording.objects.filter(lesson=self.lesson).update(egress_id='EG_1', egress_files=[{'id': 'EG_1', 'file': 'a.mp4'}])
        self.stop('video')
        self.assertTrue(self.badge())


class MissingChunksTests(StopBase):
    def info(self):
        response = self.api(self.teacher).get(f'/api/v1/lessons/{self.lesson.id}/recording/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_lost_chunks_are_counted_for_each_side_across_sessions(self):
        self.chunk('video', 3)  # boshidagi uchtasi yetib kelmagan
        self.chunk('video', 6)  # o'rtadagi ikkitasi ham
        self.chunk('video', 1, session='s2')  # yangi sessiyaning birinchisi ham
        self.chunk('audio', 0)
        self.chunk('audio', 2)
        body = self.info()
        self.assertEqual(body['missing_chunks'], {'video': 6, 'audio': 1})
        self.assertTrue(body['incomplete'])

    def test_a_complete_recording_has_nothing_missing(self):
        self.chunk('video', 0)
        self.chunk('video', 0)  # takror yuborilgan bo'lak sanalmaydi
        self.chunk('video', 1)
        body = self.info()
        self.assertEqual(body['missing_chunks'], {'video': 0, 'audio': 0})
        self.assertFalse(body['incomplete'])
