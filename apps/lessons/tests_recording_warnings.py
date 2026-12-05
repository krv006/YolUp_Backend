"""To'liq birlashmagan yozuv jim "tayyor" bo'lib qolmasligi, xom fayllari o'chirilmasligi va yiqilgan e'lon qayta urinilishi.

Haqiqiy `ffmpeg`/`ffprobe` bilan; `mkvmerge` xatosi soxta (mock).
"""
import os
import subprocess
import tempfile
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.chat.models import Message
from apps.live import services as live
from apps.notifications import services as notification_services
from apps.notifications.models import Notification

from . import services as lessons
from .models import Course, Lesson, LessonRecording
from .tests_recording_gaps import make_audio, make_video


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.dir = Path(tempfile.mkdtemp())
        patcher = override_settings(RECORDINGS_DIR=self.dir)
        patcher.enable()
        self.addCleanup(patcher.disable)
        self.teacher = User.objects.create_user(username='rw_t', password='x', role=User.Role.TEACHER)
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')

    def recording(self, **fields):
        lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), status=Lesson.Status.FINISHED)
        return LessonRecording.objects.create(lesson=lesson, **fields)

    def raw_pair(self, video_segments, audio_seconds, **fields):
        parts = []
        for i, seconds in enumerate(video_segments):
            make_video(self.dir / f'part{i}.webm', 'red', seconds)
            parts.append((self.dir / f'part{i}.webm').read_bytes())
        (self.dir / 'video.webm').write_bytes(b''.join(parts))
        make_audio(self.dir / 'audio.webm', audio_seconds)
        return self.recording(status=LessonRecording.Status.MERGING, video_file_name='video.webm',
                              audio_file_name='audio.webm', post_to_chat=False, **fields)

    def age_and_prune(self, recording):
        LessonRecording.objects.filter(pk=recording.pk).update(updated_at=timezone.now() - timedelta(days=8))
        call_command('prune_recordings', '--apply', '--drop-webm', stdout=StringIO())


class MergeWarningTests(Base):
    def test_failed_segment_append_is_recorded_and_raw_files_survive_pruning(self):
        recording = self.raw_pair([2, 3], 5)
        with patch.object(live, '_mkv_append', return_value=False):
            live._merge_recording(recording.pk)
        recording.refresh_from_db()
        self.assertEqual(recording.status, LessonRecording.Status.COMPLETED)
        self.assertIn('segment ulanmadi', recording.merge_warning)
        self.age_and_prune(recording)
        self.assertTrue((self.dir / 'video.webm').exists())
        self.assertTrue((self.dir / 'audio.webm').exists())

    def test_failed_tail_padding_is_recorded(self):
        now = timezone.now()
        recording = self.raw_pair([2], 6, video_started_at=now, audio_started_at=now)
        with patch.object(live, '_make_filler', return_value=False):
            live._merge_recording(recording.pk)
        recording.refresh_from_db()
        self.assertIn('dars oxiri kesilishi mumkin', recording.merge_warning)

    def test_clean_merge_has_no_warning_and_is_pruned(self):
        recording = self.raw_pair([3], 3)
        live._merge_recording(recording.pk)
        recording.refresh_from_db()
        self.assertEqual((recording.status, recording.merge_warning), (LessonRecording.Status.COMPLETED, ''))
        self.age_and_prune(recording)
        self.assertFalse((self.dir / 'video.webm').exists())

    def test_admins_are_told_and_a_failed_send_is_retried(self):
        User.objects.create_user(username='rw_a', password='x', role=User.Role.ADMIN)
        self.recording(status=LessonRecording.Status.COMPLETED, file_name='f.webm', merge_warning='video.webm: xato')
        with patch.object(notification_services, 'send_notification', side_effect=RuntimeError('db')):
            call_command('check_failed_recordings', stdout=StringIO())
        call_command('check_failed_recordings', stdout=StringIO())
        call_command('check_failed_recordings', stdout=StringIO())
        self.assertEqual(Notification.objects.filter(kind='recording_failed').count(), 1)


class LostDataTests(Base):
    """Yozuvning bir qismi yakuniy faylga kirmaydigan boshqa holatlar ham `merge_warning` ga tushadi."""

    def send(self, recording, data=b'late', **extra):
        lessons.upload_recording_video_chunk(
            teacher=self.teacher, lesson=recording.lesson, chunk=SimpleUploadedFile('c.webm', data), **extra,
        )
        recording.refresh_from_db()

    def test_a_chunk_after_finalization_is_kept_and_protects_the_raw_files(self):
        (self.dir / 'video.webm').write_bytes(b'raw')
        (self.dir / 'f.webm').write_bytes(b'final')
        recording = self.recording(status=LessonRecording.Status.COMPLETED, video_file_name='video.webm', file_name='f.webm')
        self.send(recording)
        self.send(recording)
        self.assertEqual(recording.merge_warning.count('Yakunlash boshlangandan keyin'), 1)
        self.age_and_prune(recording)
        self.assertEqual((self.dir / 'video.webm').read_bytes(), b'rawlatelate')

    def test_a_chunk_during_the_merge_is_not_forgotten_when_the_merge_finishes(self):
        recording = self.raw_pair([3], 3)
        original = live._equalize_ends

        def send_while_merging(*args, **kwargs):
            self.send(LessonRecording.objects.get(pk=recording.pk))
            return original(*args, **kwargs)

        with patch.object(live, '_equalize_ends', side_effect=send_while_merging):
            live._merge_recording(recording.pk)
        recording.refresh_from_db()
        self.assertEqual(recording.status, LessonRecording.Status.COMPLETED)
        self.assertIn('Yakunlash boshlangandan keyin', recording.merge_warning)

    def test_a_missing_chunk_number_is_remembered_until_the_merge(self):
        recording = self.recording(status=LessonRecording.Status.RECORDING)
        self.send(recording, session='s1', index=0)
        self.send(recording, session='s1', index=3)
        self.send(recording, session='s2', index=1)
        self.assertEqual([s.get('missing') for s in recording.video_sessions], [2, 1])
        warnings = []
        live._normalize_webm(self.dir / recording.video_file_name, recording.video_sessions, 'video', warnings)
        self.assertIn("3 ta bo'lak serverga yetib kelmagan", warnings[0])

    def normalize(self, *, second_size, from_sessions=True, unreadable=(1,)):
        raw = self.dir / 'video.webm'
        raw.write_bytes(b'x' * (100 + second_size))
        sessions = [{'offset': 0}, {'offset': 100}]
        warnings = []

        def info(path, kind):
            return None if int(path.stem.split('-')[1]) in unreadable else {'codec_name': 'vp8', 'width': 64, 'height': 64}

        def append(parts, output):
            output.write_bytes(b'ok')
            return True

        with patch.object(live, '_segment_offsets', return_value=([0, 100], from_sessions)), \
                patch.object(live, '_stream_info', side_effect=info), patch.object(live, '_mkv_append', side_effect=append):
            live._normalize_webm(raw, sessions, 'video', warnings)
        return warnings

    def test_a_large_unreadable_session_is_a_warning_but_an_empty_one_is_not(self):
        self.assertEqual(self.normalize(second_size=500), [])
        self.assertIn("1 ta sessiya o'qilmadi", self.normalize(second_size=live.DROPPED_SESSION_MIN_BYTES)[0])

    def test_session_data_that_does_not_match_the_file_is_a_warning(self):
        warnings = self.normalize(second_size=500, from_sessions=False, unreadable=())
        self.assertIn('mos kelmadi', warnings[0])


class ShortCopyTests(Base):
    """Chala chiqqan nusxa yagona to'liq manbani o'chirishga sabab bo'lmaydi."""

    def completed(self, seconds: dict, **fields):
        for name, length in seconds.items():
            if name.endswith('.mp4'):  # `make_audio` har doim WebM yozadi, bu yerda haqiqiy MP4 kerak
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'sine=duration={length}',
                                '-c:a', 'aac', str(self.dir / name)], check=True, capture_output=True)
            else:
                make_audio(self.dir / name, length)
        return self.recording(status=LessonRecording.Status.COMPLETED, **fields)

    def test_a_truncated_mp4_keeps_the_original(self):
        recording = self.completed({'final.webm': 20, 'final.mp4': 2}, file_name='final.webm', mp4_file_name='final.mp4')
        with self.assertLogs('apps', 'ERROR'):
            self.age_and_prune(recording)
        self.assertTrue((self.dir / 'final.webm').exists())
        recording.refresh_from_db()
        self.assertIn('manbadan qisqa', recording.merge_warning)

    def test_a_truncated_merge_keeps_the_raw_parts(self):
        recording = self.completed(
            {'final.webm': 2, 'video.webm': 20, 'audio.webm': 20},
            file_name='final.webm', video_file_name='video.webm', audio_file_name='audio.webm',
        )
        with self.assertLogs('apps', 'ERROR'):
            self.age_and_prune(recording)
        self.assertTrue((self.dir / 'video.webm').exists())
        self.assertTrue((self.dir / 'audio.webm').exists())

    def test_full_length_copies_are_pruned(self):
        recording = self.completed(
            {'final.webm': 20, 'final.mp4': 20, 'video.webm': 20, 'audio.webm': 21},
            file_name='final.webm', mp4_file_name='final.mp4', video_file_name='video.webm', audio_file_name='audio.webm',
        )
        self.age_and_prune(recording)
        self.assertEqual([path.name for path in self.dir.iterdir()], ['final.mp4'])


class StuckRecordingTests(Base):
    """Urinishlari tugagan yoki yarmi yo'qolgan yozuv jim qolmaydi."""

    def setUp(self):
        super().setUp()
        User.objects.create_user(username='rw_sa', password='x', role=User.Role.ADMIN)

    def exhausted(self, status, minutes_ago):
        recording = self.recording(status=status, merge_attempts=live.MERGE_MAX_ATTEMPTS)
        LessonRecording.objects.filter(pk=recording.pk).update(updated_at=timezone.now() - timedelta(minutes=minutes_ago))
        return recording

    def alerts(self):
        call_command('check_failed_recordings', stdout=StringIO())
        return Notification.objects.filter(kind='recording_failed').count()

    def test_a_recording_stuck_after_the_last_attempt_is_reported(self):
        for status in (LessonRecording.Status.MERGING, LessonRecording.Status.RECORDING):
            self.exhausted(status, minutes_ago=1)
        self.assertEqual(self.alerts(), 0)  # hali ishlanayotgan bo'lishi mumkin
        LessonRecording.objects.update(updated_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(self.alerts(), 1)

    def test_already_reported_recordings_do_not_hide_newer_ones(self):
        with patch('apps.lessons.management.commands.check_failed_recordings.REPORT_BATCH', 2):
            for minutes in (90, 80, 70):
                self.exhausted(LessonRecording.Status.FAILED, minutes_ago=minutes)
            self.assertEqual(self.alerts(), 1)
            self.assertEqual(self.alerts(), 2)  # uchinchisi keyingi ishga tushishda
            self.assertEqual(self.alerts(), 2)

    def test_a_failed_mp4_conversion_is_reported(self):
        self.recording(status=LessonRecording.Status.COMPLETED, mp4_error='converting')
        self.assertEqual(self.alerts(), 0)
        self.recording(status=LessonRecording.Status.COMPLETED, mp4_error='ffmpeg xato bilan tugadi')
        self.assertEqual(self.alerts(), 1)
        self.assertEqual(self.alerts(), 1)

    def recoverable(self, **fields):
        recording = self.recording(status=LessonRecording.Status.FAILED, post_to_chat=False, **fields)
        LessonRecording.objects.filter(pk=recording.pk).update(updated_at=timezone.now() - timedelta(hours=1))
        return recording

    def old_file(self, name):
        (self.dir / name).write_bytes(b'raw')
        past = (timezone.now() - timedelta(hours=1)).timestamp()
        os.utime(self.dir / name, (past, past))

    def test_a_broken_single_side_recording_fails_alone(self):
        self.old_file('one.webm')
        self.old_file('two.webm')
        broken = self.recoverable(video_file_name='one.webm')
        healthy = self.recoverable(video_file_name='two.webm')

        def normalize(path, *args, **kwargs):
            if path.name == 'one.webm':
                raise OSError('disk')
            return path

        with patch.object(live, '_normalize_webm', side_effect=normalize), self.assertLogs('apps', 'ERROR'):
            self.assertEqual(live.recover_recordings()['single'], 2)
        broken.refresh_from_db()
        healthy.refresh_from_db()
        self.assertEqual((broken.status, broken.error), (LessonRecording.Status.FAILED, 'disk'))
        self.assertEqual(healthy.status, LessonRecording.Status.COMPLETED)

    def test_a_lost_side_is_not_passed_off_as_a_complete_recording(self):
        self.old_file('video.webm')
        recording = self.recoverable(video_file_name='video.webm', audio_file_name='audio.webm')
        with patch.object(live, '_normalize_webm', side_effect=lambda path, *args: path), self.assertLogs('apps', 'ERROR'):
            live.recover_recordings()
        recording.refresh_from_db()
        self.assertEqual(recording.status, LessonRecording.Status.COMPLETED)
        self.assertIn("audio fayli topilmadi", recording.merge_warning)


class AnnounceRetryTests(Base):
    def ready(self):
        return self.recording(status=LessonRecording.Status.COMPLETED, file_name='f.webm')

    def test_failed_announcement_leaves_nothing_behind_and_is_retried(self):
        recording = self.ready()
        with patch('apps.lessons.services._notify_recording_ready', side_effect=RuntimeError('boom')):
            live._announce_recording_ready(recording)
        recording.refresh_from_db()
        self.assertIsNone(recording.announced_at)
        self.assertIsNotNone(recording.announce_failed_at)
        self.assertEqual(Message.objects.filter(system_key='recording_ready').count(), 0)

        self.assertEqual(live.retry_failed_announcements(), 1)
        recording.refresh_from_db()
        self.assertIsNotNone(recording.announced_at)
        self.assertIsNone(recording.announce_failed_at)
        self.assertEqual(Message.objects.filter(system_key='recording_ready').count(), 1)
        self.assertEqual(live.retry_failed_announcements(), 0)

    def test_retrying_stops_after_a_day(self):
        recording = self.ready()
        LessonRecording.objects.filter(pk=recording.pk).update(announce_failed_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(live.retry_failed_announcements(), 0)
        recording.refresh_from_db()
        self.assertIsNone(recording.announced_at)
        self.assertEqual(Message.objects.filter(system_key='recording_ready').count(), 0)

    def test_admins_learn_about_a_recording_that_was_never_announced(self):
        User.objects.create_user(username='rw_ua', password='x', role=User.Role.ADMIN)
        recording = self.ready()
        alerts = Notification.objects.filter(kind='recording_failed')
        for hours, expected in ((1, 0), (25, 1), (26, 1)):  # hali urinilmoqda; voz kechildi; takrorlanmaydi
            LessonRecording.objects.filter(pk=recording.pk).update(announce_failed_at=timezone.now() - timedelta(hours=hours))
            call_command('check_failed_recordings', stdout=StringIO())
            self.assertEqual(alerts.count(), expected, hours)

    def test_old_unannounced_recordings_are_not_announced(self):
        self.ready()
        self.assertEqual(live.retry_failed_announcements(), 0)
        self.assertEqual(Message.objects.filter(system_key='recording_ready').count(), 0)
