"""Mobil ilovadan kelgan yozuv (2026-12-22): telefon MediaRecorder kabi WebM emas, MP4 (H.264/AAC) va M4A yozadi.

Avval server faqat WebM'ni tanirdi: H.264 `.webm` ga nusxalanmay birlashtirish `failed` bo'lardi, bir nechta MP4 ketma-ket kelsa
esa faqat birinchisi o'qilardi. Fayllar haqiqiy `ffmpeg` bilan yasaladi va API orqali bo'lak-bo'lak yuboriladi.
"""
import subprocess
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.lessons.management.commands.prune_recordings import _shortfall
from apps.live.services import _media_duration, _merge_recording, _stream_info, finalize_single_side

from . import tests_recording_gaps as gaps  # modul: baza sinfi bu yerda qayta yig'ilmasin
from . import transcode
from .models import Lesson, LessonRecording
from .tests_recording_gaps import T0, is_blue, is_red, make_audio, make_video


def make_mp4(path, color, seconds, *, size='64x64', codec='libx264', sound=False):
    source = ['-f', 'lavfi', '-i', f'color=c={color}:s={size}:r=10:d={seconds}']
    if sound:
        source += ['-f', 'lavfi', '-i', f'sine=duration={seconds}', '-c:a', 'aac']
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', *source, '-c:v', codec, '-pix_fmt', 'yuv420p', '-g', '10',
                    '-f', 'mp4', str(path)], check=True, capture_output=True)


def picture_at(path, second):
    """Pleer `second` da ko'rsatadigan kadrning markaziy nuqtasi: boshidan o'zgarmas kadr tezligida o'qiladi, chunki tanaffusda
    kadr uzoq turadi va `-ss` bilan qidirish keyingi kadrga sakrab ketadi."""
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(path), '-an', '-vf', 'fps=10,crop=2:2,scale=1:1',
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], check=True, capture_output=True).stdout
    return tuple(raw[int(second * 10) * 3:][:3])


def make_m4a(path, seconds):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'sine=duration={seconds}', '-c:a', 'aac',
                    '-f', 'mp4', str(path)], check=True, capture_output=True)


class MobileRecordingTests(gaps.RecordingGapTests):
    # Umumiy bazaning o'z testlari bu yerda qayta yurmasin
    for _name in [n for n in dir(gaps.RecordingGapTests) if n.startswith('test_')]:
        locals()[_name] = None
    del _name

    def setUp(self):
        super().setUp()
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.LIVE)
        self.client.force_authenticate(self.teacher)

    def send(self, kind, path, *, session='s1', index=0, at=0, parts=1):
        """Faylni `parts` bo'lakka bo'lib yuboradi; keyingi bo'lak raqamini qaytaradi."""
        data = path.read_bytes()
        step = len(data) // parts + 1
        for i in range(parts):
            r = self.client.post(f'/api/v1/lessons/{self.lesson.id}/recording/{kind}/', {
                'chunk': SimpleUploadedFile(path.name, data[i * step:(i + 1) * step]), 'session': session, 'index': index + i,
                'started_at': (T0 + timedelta(seconds=at)).isoformat(),
            }, format='multipart')
            self.assertEqual(r.status_code, 204, r.content)
        return index + parts

    def mp4(self, name, *args, **kwargs):
        make_mp4(self.tmp / name, *args, **kwargs)
        return self.tmp / name

    def m4a(self, name, seconds):
        make_m4a(self.tmp / name, seconds)
        return self.tmp / name

    def merged(self):
        recording = LessonRecording.objects.get(lesson=self.lesson)
        _merge_recording(recording.pk)
        recording.refresh_from_db()
        self.assertEqual(recording.status, LessonRecording.Status.COMPLETED, recording.error)
        return recording, self.tmp / recording.file_name

    def test_one_mp4_and_m4a_sent_in_parts(self):
        self.send('video', self.mp4('v.mp4', 'red', 4), parts=3)
        self.send('audio', self.m4a('a.m4a', 4), parts=2)
        recording, final = self.merged()
        self.assertEqual(recording.merge_warning, '')
        self.assertAlmostEqual(_media_duration(final), 4, delta=0.4)
        self.assertIsNotNone(_stream_info(final, 'audio'))
        self.assertTrue(is_red(picture_at(final, 2)))

    def test_every_chunk_is_a_complete_mp4(self):
        """Yozgichni har N soniyada to'xtatib-yoqadigan ilova: bitta sessiya, har bo'lak mustaqil fayl."""
        self.send('video', self.mp4('v1.mp4', 'red', 2), index=0)
        self.send('video', self.mp4('v2.mp4', 'blue', 2), index=1)
        self.send('audio', self.m4a('a1.m4a', 2), index=0)
        self.send('audio', self.m4a('a2.m4a', 2), index=1)
        _recording, final = self.merged()
        self.assertAlmostEqual(_media_duration(final), 4, delta=0.5)
        self.assertTrue(is_red(picture_at(final, 1)))
        self.assertTrue(is_blue(picture_at(final, 3)))

    def test_gap_between_sessions_is_kept(self):
        self.send('video', self.mp4('v1.mp4', 'red', 2), session='s1')
        self.send('video', self.mp4('v2.mp4', 'blue', 2), session='s2', at=6)
        self.send('audio', self.m4a('a.m4a', 8))
        _recording, final = self.merged()
        self.assertAlmostEqual(_media_duration(final), 8, delta=0.5)
        self.assertTrue(is_red(picture_at(final, 5)))  # tanaffusda oxirgi kadr turadi
        self.assertTrue(is_blue(picture_at(final, 7)))

    def test_rotated_phone_changes_the_frame_size(self):
        self.send('video', self.mp4('v1.mp4', 'red', 2, size='64x128'), session='s1')
        self.send('video', self.mp4('v2.mp4', 'blue', 2, size='128x64'), session='s2', at=2)
        self.send('audio', self.m4a('a.m4a', 4))
        _recording, final = self.merged()
        self.assertAlmostEqual(_media_duration(final), 4, delta=0.5)
        self.assertTrue(is_red(picture_at(final, 1)))
        self.assertTrue(is_blue(picture_at(final, 3)))

    def test_lesson_started_in_browser_and_continued_on_phone(self):
        make_video(self.tmp / 'v1.webm', 'red', 2)
        make_audio(self.tmp / 'a1.webm', 2)
        self.send('video', self.tmp / 'v1.webm', session='web')
        self.send('audio', self.tmp / 'a1.webm', session='web')
        self.send('video', self.mp4('v2.mp4', 'blue', 2), session='phone', at=2)
        self.send('audio', self.m4a('a2.m4a', 2), session='phone', at=2)
        _recording, final = self.merged()
        self.assertAlmostEqual(_media_duration(final), 4, delta=0.5)
        self.assertTrue(is_red(picture_at(final, 1)))
        self.assertTrue(is_blue(picture_at(final, 3)))

    def test_single_file_with_its_own_sound(self):
        """Ilova ekran va ovozni bitta MP4 ga yozib, faqat `recording/video/` ga yuborsa ovoz yo'qolmaydi."""
        self.send('video', self.mp4('v1.mp4', 'red', 2, sound=True), index=0)
        self.send('video', self.mp4('v2.mp4', 'blue', 2, sound=True), index=1)
        finalize_single_side(self.lesson.id)
        recording = LessonRecording.objects.get(lesson=self.lesson)
        self.assertEqual(recording.status, LessonRecording.Status.COMPLETED, recording.error)
        final = self.tmp / recording.file_name
        self.assertAlmostEqual(_media_duration(final), 4, delta=0.5)
        self.assertIsNotNone(_stream_info(final, 'audio'))

    def test_result_is_converted_to_a_playable_mp4(self):
        self.send('video', self.mp4('v.mp4', 'red', 3))
        self.send('audio', self.m4a('a.m4a', 3))
        recording, _final = self.merged()
        self.assertTrue(transcode.needs_mp4(recording))
        transcode.convert(recording.pk)
        recording.refresh_from_db()
        self.assertTrue(recording.mp4_file_name.endswith('.mp4'), recording.mp4_error)
        self.assertEqual(_stream_info(self.tmp / recording.mp4_file_name, 'video')['codec_name'], 'h264')

    def test_unfinished_mp4_is_reported_not_hidden(self):
        """Ilova yozish o'rtasida o'chib qolgan (`moov` yo'q): birinchi fayl saqlanadi, yo'qolgan qism ogohlantirishda ko'rinadi."""
        self.send('video', self.mp4('v1.mp4', 'red', 3), session='s1')
        broken = self.mp4('v2.mp4', 'blue', 3, size='640x480')
        data = broken.read_bytes()
        broken.write_bytes(data[:data.index(b'moov') - 4] + b'\0' * 20000)
        self.send('video', broken, session='s2', at=3)
        self.send('audio', self.m4a('a.m4a', 3))
        recording, final = self.merged()
        self.assertTrue(is_red(picture_at(final, 1)))
        self.assertIn("sessiya o'qilmadi", recording.merge_warning)

    def test_raw_files_are_kept_when_the_result_covers_only_the_first_document(self):
        """Tozalash asl faylning HAMMA hujjatini o'lchaydi: aks holda chala nusxa "yetarli" ko'rinib, asl fayl o'chib ketardi."""
        first, second = self.mp4('v1.mp4', 'red', 10), self.mp4('v2.mp4', 'blue', 10)
        raw = self.tmp / 'raw.mp4'
        raw.write_bytes(first.read_bytes() + second.read_bytes())
        self.assertIn('manbadan qisqa', _shortfall(first, [raw]))
        self.assertEqual(_shortfall(self.mp4('full.mp4', 'red', 20), [raw]), '')
