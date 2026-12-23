"""Server tomonda dars yozuvi (LiveKit Egress, 2026-12-24): telefondan o'tkazilgan dars ham yoziladi."""
import os
import shutil
import tempfile
import time
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from livekit.protocol.egress import EgressStatus

from apps.accounts.models import User
from apps.lessons import services as lesson_services
from apps.lessons.models import Course, Lesson, LessonRecording
from apps.live import egress
from apps.live import services as live_services


class FakeLiveKit:
    """LiveKitAPI o'rnini bosadi: xonalar va faol Egress'lar ro'yxati, boshlangan/to'xtatilganlarni yozib boradi."""

    def __init__(self, rooms=(), active=()):
        self.rooms = dict(rooms)          # nom -> ishtirokchilar soni
        self.active = list(active)        # (xona, egress_id)
        self.started, self.stopped = [], []
        outer = self

        class _Egress:
            async def list_egress(self, request):
                items = [SimpleNamespace(egress_id=eid, status=EgressStatus.EGRESS_ACTIVE)
                         for room, eid in outer.active if room == request.room_name]
                return SimpleNamespace(items=items)

            async def start_room_composite_egress(self, request):
                outer.started.append(request)
                eid = f'EG_{len(outer.started)}'
                outer.active.append((request.room_name, eid))
                return SimpleNamespace(egress_id=eid)

            async def stop_egress(self, request):
                outer.stopped.append(request.egress_id)
                outer.active = [(r, e) for r, e in outer.active if e != request.egress_id]

        class _Room:
            async def list_rooms(self, request):
                return SimpleNamespace(rooms=[SimpleNamespace(name=n, num_participants=c) for n, c in outer.rooms.items()])

        self.egress, self.room = _Egress(), _Room()

    async def aclose(self):
        pass


class EgressTestBase(TestCase):
    def setUp(self):
        cache.clear()
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        overrides = override_settings(RECORDING_EGRESS=True, RECORDINGS_DIR=self.dir, RECORDINGS_LOCAL=True)
        overrides.enable()
        self.addCleanup(overrides.disable)
        self.teacher = User.objects.create_user(username='eg_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.course = Course.objects.create(teacher=self.teacher, title='Egress')
        self.lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), duration_min=45, status=Lesson.Status.LIVE)
        self.lk = FakeLiveKit(rooms={self.lesson.room_name: 2})
        patcher = mock.patch.object(egress, '_client', side_effect=lambda: self.lk)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _write_part(self, name, size=2048, age=120):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'\0' * size)
        old = time.time() - age
        os.utime(path, (old, old))
        return path

    def _finish(self, **fields):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.FINISHED)
        defaults = {'ended_at': timezone.now() - timedelta(minutes=2), 'post_to_chat': True}
        defaults.update(fields)
        LessonRecording.objects.filter(lesson=self.lesson).update(**defaults)


class StartTests(EgressTestBase):
    def test_a_live_lesson_with_people_in_the_room_starts_one_recording(self):
        self.assertTrue(egress.ensure_started(self.lesson.id))
        request = self.lk.started[0]
        self.assertEqual(request.room_name, self.lesson.room_name)
        self.assertEqual(request.layout, 'speaker')
        self.assertTrue(request.file_outputs[0].filepath.startswith(f'/out/egress/{self.lesson.room_name}-'))
        recording = LessonRecording.objects.get(lesson=self.lesson)
        self.assertEqual(recording.status, LessonRecording.Status.RECORDING)
        self.assertEqual(recording.egress_id, 'EG_1')
        self.assertEqual(len(recording.egress_files), 1)
        self.assertTrue(recording.egress_files[0]['file'].startswith('egress/'))
        self.assertTrue(egress.waiting(recording))

    def test_no_second_recording_while_one_is_active(self):
        egress.ensure_started(self.lesson.id)
        cache.clear()
        self.assertFalse(egress.ensure_started(self.lesson.id))
        self.assertEqual(len(self.lk.started), 1)

    def test_an_empty_or_missing_room_is_retried_later(self):
        self.lk.rooms = {}
        self.assertFalse(egress.ensure_started(self.lesson.id))
        self.lk.rooms = {self.lesson.room_name: 1}
        self.assertTrue(egress.ensure_started(self.lesson.id))  # qulf qolib ketmagan

    def test_a_reopened_room_adds_a_new_part(self):
        egress.ensure_started(self.lesson.id)
        self.lk.active = []  # o'qituvchi chiqib ketdi, xona yopildi, Egress tugadi
        cache.clear()
        egress.ensure_started(self.lesson.id)
        recording = LessonRecording.objects.get(lesson=self.lesson)
        self.assertEqual([p['id'] for p in recording.egress_files], ['EG_1', 'EG_2'])

    def test_disabled_does_nothing(self):
        with override_settings(RECORDING_EGRESS=False):
            self.assertFalse(egress.ensure_started(self.lesson.id))
            self.assertEqual(egress.sync(), {'started': 0, 'stopped': 0, 'finalized': 0})
        self.assertEqual(self.lk.started, [])

    def test_livekit_errors_do_not_break_anything(self):
        with mock.patch.object(egress, '_client', side_effect=RuntimeError('egress yo\'q')):
            self.assertFalse(egress.ensure_started(self.lesson.id))
        self.assertFalse(LessonRecording.objects.filter(lesson=self.lesson).exists())

    def test_teacher_join_starts_recording_in_the_background(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.SCHEDULED)
        self.lesson.refresh_from_db()
        with mock.patch.object(egress, 'ensure_started_soon') as soon, self.captureOnCommitCallbacks(execute=True):
            live_services.issue_room_token(user=self.teacher, lesson_id=self.lesson.id)
        soon.assert_called_once_with(self.lesson.id)

    def test_sync_starts_recordings_for_live_lessons(self):
        report = egress.sync()
        self.assertEqual(report['started'], 1)
        self.assertTrue((self.dir / 'egress').is_dir())


class FinishTests(EgressTestBase):
    def setUp(self):
        super().setUp()
        egress.ensure_started(self.lesson.id)
        self.recording = LessonRecording.objects.get(lesson=self.lesson)
        self.part = self.recording.egress_files[0]['file']

    def test_finishing_the_lesson_stops_the_recording(self):
        with self.captureOnCommitCallbacks(execute=True):
            lesson_services.finish_lesson(teacher=self.teacher, lesson=self.lesson)
        self.assertEqual(self.lk.stopped, ['EG_1'])

    def test_a_finished_lesson_gets_the_egress_file_and_is_announced(self):
        self.lk.active = []
        self._write_part(self.part)
        self._finish()
        with mock.patch.object(lesson_services, 'publish_recording_message') as publish:
            report = egress.sync()
        self.assertEqual(report['finalized'], 1)
        self.recording.refresh_from_db()
        self.assertEqual(self.recording.status, LessonRecording.Status.COMPLETED)
        self.assertEqual(self.recording.file_name, self.part)
        self.assertTrue(self.recording.file_name.endswith('.mp4'))
        self.assertEqual(self.recording.mp4_file_name, '')
        self.assertFalse(self.recording.convert_required)
        self.assertIsNotNone(self.recording.egress_done_at)
        publish.assert_called_once()

    def test_waits_while_the_file_is_still_being_written(self):
        self.lk.active = []
        self._write_part(self.part, age=0)
        self._finish()
        self.assertEqual(egress.sync()['finalized'], 0)

    def test_an_egress_still_running_after_finish_is_stopped(self):
        self._finish()
        report = egress.sync()
        self.assertEqual((report['stopped'], report['finalized']), (1, 0))
        self.assertEqual(self.lk.stopped, ['EG_1'])

    def test_no_file_falls_back_to_the_browser_recording(self):
        self.lk.active = []
        self._finish()
        with mock.patch.object(live_services, 'maybe_start_merge') as merge:
            egress.sync()
        merge.assert_called_once_with(self.lesson.id)
        self.recording.refresh_from_db()
        self.assertIsNotNone(self.recording.egress_done_at)
        self.assertFalse(egress.waiting(self.recording))

    def test_browser_merge_waits_for_egress(self):
        self._finish(video_file_name='v.webm', audio_file_name='a.webm',
                     video_ready_at=timezone.now(), audio_finalized_at=timezone.now())
        with mock.patch.object(live_services._merge_executor, 'submit') as submit:
            live_services.maybe_start_merge(self.lesson.id)
        submit.assert_not_called()

    def test_recording_screen_does_not_mark_it_failed_while_waiting(self):
        self._finish(ended_at=timezone.now() - timedelta(minutes=10))
        lesson_services.recording_info(user=self.teacher, lesson=Lesson.objects.get(pk=self.lesson.pk))
        self.recording.refresh_from_db()
        self.assertEqual(self.recording.status, LessonRecording.Status.RECORDING)

    def test_parts_that_cannot_be_joined_keep_the_longest_and_warn(self):
        LessonRecording.objects.filter(pk=self.recording.pk).update(egress_files=[
            {'id': 'EG_1', 'file': 'egress/a.mp4'}, {'id': 'EG_2', 'file': 'egress/b.mp4'},
        ])
        self.lk.active = []
        self._write_part('egress/a.mp4', size=1000)
        self._write_part('egress/b.mp4', size=5000)
        self._finish()
        with mock.patch.object(egress, '_concat', return_value=False), mock.patch.object(lesson_services, 'publish_recording_message'):
            egress.sync()
        self.recording.refresh_from_db()
        self.assertEqual(self.recording.file_name, 'egress/b.mp4')
        self.assertIn('egress', self.recording.merge_warning)  # prune_recordings xom fayllarni saqlaydi

    @mock.patch.object(lesson_services, 'publish_recording_message')
    def test_parts_are_joined_into_one_file(self, _publish):
        if not shutil.which('ffmpeg'):
            self.skipTest('ffmpeg yo\'q')
        import subprocess
        names = ['egress/p1.mp4', 'egress/p2.mp4']
        for name in names:
            (self.dir / name).parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=160x120:rate=10:duration=1',
                            '-f', 'lavfi', '-i', 'sine=duration=1', '-c:v', 'libx264', '-c:a', 'aac', '-shortest',
                            str(self.dir / name)], check=True)
            old = time.time() - 120
            os.utime(self.dir / name, (old, old))
        LessonRecording.objects.filter(pk=self.recording.pk).update(
            egress_files=[{'id': f'EG_{i}', 'file': n} for i, n in enumerate(names)])
        self.lk.active = []
        self._finish()
        egress.sync()
        self.recording.refresh_from_db()
        self.assertEqual(self.recording.file_name, f'egress/{self.lesson.room_name}.mp4')
        self.assertTrue((self.dir / self.recording.file_name).exists())
        self.assertFalse(any((self.dir / n).exists() for n in names))
