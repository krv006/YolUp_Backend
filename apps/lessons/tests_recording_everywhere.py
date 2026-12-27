"""Yozuv hamma joyda bir xil ko'rinadi: dars ro'yxati, dars sahifasi, Materiallar va yozuv sahifasi (2026-12-28).
Server (Egress) yozgan darsda brauzer bo'laklari yo'q: avval u Materiallarda chiqmasdi, yozuv sahifasi esa ochilardi."""
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import ParentChildLink, User

from .models import Course, Enrollment, Lesson, LessonRecording

R = LessonRecording.Status
PART = [{'id': 'EG_1', 'file': 'egress/a.mp4'}]


class RecordingEverywhereTests(TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        overrides = override_settings(RECORDINGS_DIR=self.dir, RECORDINGS_LOCAL=True)
        overrides.enable()
        self.addCleanup(overrides.disable)
        self.teacher = User.objects.create_user(username='re_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user(username='re_s', password='x', role=User.Role.STUDENT)
        self.parent = User.objects.create_user(username='re_p', password='x', role=User.Role.PARENT)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        self.course = Course.objects.create(teacher=self.teacher, title='Matematika')
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        now = timezone.now()
        self.lesson = Lesson.objects.create(course=self.course, title='z', starts_at=now, status=Lesson.Status.FINISHED, first_live_at=now)

    def record(self, **fields):
        fields.setdefault('ended_at', timezone.now())
        if fields.get('file_name'):
            path = self.dir / fields['file_name']
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'x' * 10)
        LessonRecording.objects.filter(lesson=self.lesson).delete()
        return LessonRecording.objects.create(lesson=self.lesson, **fields)

    def seen(self, user):
        """Shu foydalanuvchi har joyda nimani ko'radi: (ro'yxat, dars, materiallar ro'yxati, soni, papka)."""
        client = APIClient()
        client.force_authenticate(user)
        get = lambda url: client.get(f'/api/v1/{url}').json()  # noqa: E731
        rows = get('lessons/')
        card = (rows['results'] if isinstance(rows, dict) else rows)[0]
        detail = get(f'lessons/{self.lesson.id}/')
        folder = [row for row in get(f'materials/courses/{self.course.id}/lessons/')['lessons'] if row['id'] == str(self.lesson.id)]
        count = next(row for row in get('materials/courses/') if row['id'] == str(self.course.id))['recording_count']
        inside = get(f'materials/lessons/{self.lesson.id}/')['recording']
        self.assertEqual(card['recording_status'], detail['recording_status'])
        flags = {card['has_recording'], detail['has_recording'], bool(folder and folder[0]['has_recording']), count == 1, inside is not None}
        self.assertEqual(len(flags), 1, 'joylar bir-biriga zid')
        return flags.pop(), card['recording_status'], inside and inside['status']

    def test_ready_server_recording_is_everywhere_for_everyone(self):
        self.record(status=R.COMPLETED, file_name='egress/a.mp4', egress_files=PART, egress_id='EG_1', egress_done_at=timezone.now())
        for user in (self.teacher, self.student, self.parent):
            self.assertEqual(self.seen(user), (True, 'ready', 'completed'), user.role)

    def test_server_recording_being_prepared_is_shown_to_the_teacher(self):
        self.record(status=R.RECORDING, egress_files=PART, egress_id='EG_1')
        self.assertEqual(self.seen(self.teacher), (True, 'processing', 'merging'))
        for user in (self.student, self.parent):
            self.assertEqual(self.seen(user), (False, None, None), user.role)
        client = APIClient()
        client.force_authenticate(self.teacher)
        page = client.get(f'/api/v1/lessons/{self.lesson.id}/recording/').json()
        self.assertEqual((page['status'], page['ready'], page['stream_url']), ('merging', False, None))

    def test_a_recording_without_any_file_is_failed_not_hidden(self):
        self.record(status=R.RECORDING, egress_files=PART, egress_id='EG_1', egress_done_at=timezone.now(),
                    ended_at=timezone.now() - timedelta(minutes=10))
        self.assertEqual(self.seen(self.teacher), (False, 'failed', None))
        client = APIClient()
        client.force_authenticate(self.teacher)
        page = client.get(f'/api/v1/lessons/{self.lesson.id}/recording/').json()
        self.assertEqual(page['status'], 'failed')
        self.assertNotIn('ekranni ulashmagan', page['error'])  # server yozgan: o'qituvchini ayblamaymiz
        self.assertEqual(self.seen(self.student), (False, None, None))

    def test_live_lesson_being_recorded(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.LIVE)
        self.record(status=R.RECORDING, egress_files=PART, egress_id='EG_1', ended_at=None)
        self.assertEqual(self.seen(self.teacher), (True, 'recording', 'recording'))
        self.assertEqual(self.seen(self.student), (False, None, None))

    def test_waiting_for_mp4_and_giving_up(self):
        self.record(status=R.COMPLETED, file_name='a.webm', convert_required=True)
        self.assertEqual(self.seen(self.teacher), (True, 'processing', 'converting'))
        self.assertEqual(self.seen(self.student), (False, None, None))
        # 12 soatdan keyin asl WebM ochiladi — ro'yxatlar ham shuni bilishi kerak
        self.record(status=R.COMPLETED, file_name='a.webm', convert_required=True, ended_at=timezone.now() - timedelta(hours=13))
        for user in (self.teacher, self.student):
            self.assertEqual(self.seen(user), (True, 'ready', 'completed'), user.role)

    def test_no_recording(self):
        self.assertEqual(self.seen(self.teacher), (False, None, None))
        self.assertEqual(self.seen(self.student), (False, None, None))
