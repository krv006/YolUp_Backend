"""Admin panel mobil versiyasi uchun qo'shimcha maydonlar va endpointlar (2026-12-04 so'rovi)."""
import io
from datetime import timedelta
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.chat.models import ChatRoom, SpamReport
from apps.homework.models import Assignment, Submission
from apps.lessons.models import Attendance, Lesson, LessonRecording
from apps.monitoring.models import ClientHealthReport, ResourceSample
from apps.notifications.models import Notification
from apps.notifications.services import announce_title
from apps.quizzes.models import Quiz
from apps.support.models import SupportTicket

from .models import ComplaintNumber, PlanPayment, TeacherRejection
from .tests import Base, make

PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 32


class AvatarTests(Base):
    def test_avatar_url_is_absolute_or_null_everywhere(self):
        self.teacher.avatar.save('t.png', ContentFile(PNG), save=True)
        self.admin.avatar.save('a.png', ContentFile(PNG), save=True)
        self.sub()
        me = self.get('/me').json()
        self.assertTrue(me['avatarUrl'].startswith('http://testserver/media/avatars/'), me)
        roster = self.get('/teachers/roster').json()
        self.assertTrue(roster['teachers'][0]['avatarUrl'].startswith('http://testserver/media/avatars/'))
        applicant = make('ap_new', 'teacher', is_approved=False)
        row = next(a for a in self.get('/teachers/roster').json()['applicants'] if a['id'] == str(applicant.pk))
        self.assertIsNone(row['avatarUrl'])
        plan_row = self.get('/plans/demo/teachers').json()[0]
        self.assertIn('avatarUrl', plan_row)
        self.assertIn('avatarUrl', self.get(f'/teachers/{self.teacher.pk}/stats').json())

    def test_avatar_on_ticket_requester_complaint_and_recipient(self):
        self.student.avatar.save('s.png', ContentFile(PNG), save=True)
        SupportTicket.objects.create(user=self.student, subject='x', number=1)
        self.assertTrue(self.get('/support/tickets').json()[0]['requester']['avatarUrl'].startswith('http://testserver/media/avatars/'))
        room = ChatRoom.objects.create(kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student)
        SpamReport.objects.create(reporter=self.teacher, reported=self.student, room=room, reason='other')
        complaint = self.get('/complaints').json()[0]
        self.assertTrue(complaint['accused']['avatarUrl'].startswith('http://testserver/'))
        self.assertIsNone(complaint['reporter']['avatarUrl'])
        found = self.get('/announcements/recipients?q=ap_s1').json()[0]
        self.assertTrue(found['avatarUrl'].startswith('http://testserver/'))


class RejectApplicantTests(Base):
    def setUp(self):
        super().setUp()
        self.applicant = make('ap_apply', 'teacher', is_approved=False, first_name='Yangi', last_name='Ariza')

    def test_reject_hides_the_applicant_and_blocks_the_account(self):
        resp = self.post(f'/teacher-applicants/{self.applicant.pk}/reject', {'reason': "Hujjatlar to'liq emas"})
        self.assertEqual(resp.status_code, 204, resp.content)
        self.applicant.refresh_from_db()
        self.assertFalse(self.applicant.is_active)
        self.assertEqual(TeacherRejection.objects.get(teacher=self.applicant).reason, "Hujjatlar to'liq emas")
        ids = [a['id'] for a in self.get('/teachers/roster').json()['applicants']]
        self.assertNotIn(str(self.applicant.pk), ids)
        self.assertEqual(self.get('/badges').json()['pendingApplicants'], 0)

    def test_reason_is_optional(self):
        self.assertEqual(self.post(f'/teacher-applicants/{self.applicant.pk}/reject').status_code, 204)
        self.assertEqual(TeacherRejection.objects.get(teacher=self.applicant).reason, '')

    def test_rejecting_twice_or_an_approved_teacher_is_409(self):
        self.post(f'/teacher-applicants/{self.applicant.pk}/reject')
        self.assertEqual(self.post(f'/teacher-applicants/{self.applicant.pk}/reject').status_code, 409)
        self.assertEqual(self.post(f'/teacher-applicants/{self.teacher.pk}/reject').status_code, 409)  # allaqachon tasdiqlangan

    def test_bad_input_and_unknown_id(self):
        self.assertEqual(self.post(f'/teacher-applicants/{self.applicant.pk}/reject', {'reason': 5}).status_code, 400)
        self.assertEqual(self.post(f'/teacher-applicants/{self.applicant.pk}/reject', {'reason': 'x' * 501}).status_code, 400)
        self.assertEqual(self.post('/teacher-applicants/00000000-0000-0000-0000-000000000000/reject').status_code, 404)
        self.assertFalse(TeacherRejection.objects.exists())

    def test_only_admins_and_approving_later_restores_the_account(self):
        self.client.force_authenticate(self.student)
        self.assertEqual(self.post(f'/teacher-applicants/{self.applicant.pk}/reject').status_code, 403)
        self.client.force_authenticate(self.admin)
        self.post(f'/teacher-applicants/{self.applicant.pk}/reject')
        self.assertEqual(self.post(f'/teacher-applicants/{self.applicant.pk}/approve').status_code, 200)
        self.applicant.refresh_from_db()
        self.assertTrue(self.applicant.is_active and self.applicant.is_approved)
        self.assertFalse(TeacherRejection.objects.exists())


class PaymentHistoryTests(Base):
    def test_lists_move_plan_and_extend_newest_first(self):
        self.sub()
        self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'pro', 'months': 1})
        self.post(f'/teachers/{self.teacher.pk}/extend-subscription', {'months': 3})
        rows = self.get(f'/teachers/{self.teacher.pk}/payments').json()
        self.assertEqual([r['kind'] for r in rows], ['extend-subscription', 'move-plan'])
        self.assertEqual([(r['planId'], r['months']) for r in rows], [('pro', 3), ('pro', 1)])
        self.assertEqual(rows[1]['amount'], PlanPayment.objects.filter(kind='move-plan').get().amount)
        self.assertTrue(rows[0]['paidAt'].endswith('+05:00'))
        self.assertEqual(set(rows[0]), {'id', 'planId', 'amount', 'months', 'paidAt', 'kind'})

    def test_empty_and_unknown_teacher(self):
        self.assertEqual(self.get(f'/teachers/{self.teacher.pk}/payments').json(), [])
        self.assertEqual(self.get('/teachers/00000000-0000-0000-0000-000000000000/payments').status_code, 404)


class TeacherStatsExtraTests(Base):
    def test_attendance_homework_and_tests(self):
        stats = self.get(f'/teachers/{self.teacher.pk}/stats').json()
        self.assertEqual((stats['attendanceRate'], stats['homeworkSubmitRate'], stats['testsCreated']), (None, None, 0))
        course = self.give_courses(students=4)[0]  # 4 o'quvchi
        lesson = self.finished_lesson(course)
        students = [e.student for e in course.enrollments.all()]
        for s in students[:3]:
            Attendance.objects.create(lesson=lesson, student=s, joined_at=timezone.now())
        homework = Assignment.objects.create(course=course, author=self.teacher, title='Vazifa', due_at=timezone.now() + timedelta(days=1))
        for s in students[:2]:
            Submission.objects.create(assignment=homework, student=s)
        Quiz.objects.create(course=course, author=self.teacher, title='T1', status='published')
        Quiz.objects.create(course=course, author=self.teacher, title='T2', status='draft')
        stats = self.get(f'/teachers/{self.teacher.pk}/stats').json()
        self.assertEqual(stats['attendanceRate'], 75.0)
        self.assertEqual(stats['homeworkSubmitRate'], 50.0)
        self.assertEqual(stats['testsCreated'], 1)  # qoralama sanalmaydi


class AnnouncementTitleTests(Base):
    def test_title_is_stored_returned_and_used_for_push(self):
        resp = self.post('/announcements', {'audience': {'kind': 'user', 'userId': str(self.student.pk)}, 'text': 'Salom', 'title': 'Muhim xabar'})
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()['title'], 'Muhim xabar')
        note = Notification.objects.get(kind='admin_announcement')
        self.assertEqual(announce_title(note), 'Muhim xabar')
        self.assertEqual(self.get('/announcements').json()['items'][0]['title'], 'Muhim xabar')

    def test_title_is_optional_and_validated(self):
        resp = self.post('/announcements', {'audience': {'kind': 'all'}, 'text': 'Hammaga'})
        self.assertEqual(resp.status_code, 201)
        self.assertIsNone(resp.json()['title'])
        self.assertEqual(announce_title(Notification.objects.get(kind='admin_announcement')), '')
        for bad in (7, 'x' * 121):
            self.assertEqual(self.post('/announcements', {'audience': {'kind': 'all'}, 'text': 'a', 'title': bad}).status_code, 400)


class ComplaintNumberTests(Base):
    def test_numbers_follow_creation_order_and_stay_stable(self):
        room = ChatRoom.objects.create(kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student)
        first = SpamReport.objects.create(reporter=self.teacher, reported=self.student, room=room, reason='other')
        second = SpamReport.objects.create(reporter=self.student, reported=self.teacher, room=room, reason='insult')
        rows = {r['id']: r for r in self.get('/complaints').json()}
        self.assertEqual((rows[str(first.pk)]['number'], rows[str(second.pk)]['number']), (1, 2))
        third = SpamReport.objects.create(reporter=self.teacher, reported=self.student, room=room, reason='other')
        rows = {r['id']: r for r in self.get('/complaints').json()}
        self.assertEqual((rows[str(first.pk)]['number'], rows[str(third.pk)]['number']), (1, 3))
        decided = self.post(f'/complaints/{second.pk}/approve').json()
        self.assertEqual(decided['number'], 2)
        self.assertEqual(ComplaintNumber.objects.count(), 3)

    def test_chat_context(self):
        room = ChatRoom.objects.create(kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student)
        SpamReport.objects.create(reporter=self.teacher, reported=self.student, room=room, reason='other')
        self.assertEqual(self.get('/complaints').json()[0]['chat'], {'kind': 'private', 'title': None})


class TelemetryTests(Base):
    def report(self, user, lesson, tracks, ago=0):
        row = ClientHealthReport.objects.create(lesson=lesson, user=user, role=user.role, tracks=tracks)
        if ago:
            ClientHealthReport.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(minutes=ago))
        return row

    def setUp(self):
        super().setUp()
        self.lesson = self.finished_lesson(self.give_courses()[0])

    def test_active_connections_counts_recent_distinct_users(self):
        self.report(self.student, self.lesson, [])
        self.report(self.student, self.lesson, [])
        self.report(self.teacher, self.lesson, [], ago=10)  # eski: sanalmaydi
        self.assertEqual(self.get('/system/health').json()['server']['activeConnections'], 1)

    def test_uptime_percent(self):
        self.assertIsNone(self.get('/system/server-history?hours=24').json()['uptimePercent'])
        now = timezone.now()
        for i in range(10):  # 10 daqiqa, har daqiqada namuna
            row = ResourceSample.objects.create(cpu_percent=10, memory_percent=20, memory_used_mb=100, memory_total_mb=1000)
            ResourceSample.objects.filter(pk=row.pk).update(created_at=now - timedelta(minutes=10 - i))
        self.assertEqual(self.get('/system/server-history?hours=24').json()['uptimePercent'], 100.0)

    def test_client_device_details(self):
        tracks = [{'source': 'camera', 'width': 1920, 'height': 1080, 'rtt': 40}, {'source': 'microphone', 'bitrate': 32000, 'rtt': 60}]
        self.report(self.student, self.lesson, tracks)
        user = self.get('/system/client-health').json()['users'][0]
        self.assertEqual((user['avgLatencyMs'], user['videoResolution'], user['micActive']), (50, '1080p HD', True))
        self.assertIsNone(user['packetLossPercent'])

    def test_client_device_details_missing_data_is_null(self):
        self.report(self.teacher, self.lesson, [{'source': 'screen_share', 'fps': 20}])
        user = self.get('/system/client-health').json()['users'][0]
        self.assertEqual((user['avgLatencyMs'], user['videoResolution'], user['micActive']), (None, None, None))


class RecordingsListTests(Base):
    def test_list_shape_and_limit(self):
        course = self.give_courses()[0]
        course.title = 'Ingliz tili A1'
        course.save()
        for n in range(3):
            lesson = Lesson.objects.create(course=course, title=f'{n + 1}-dars', starts_at=timezone.now() - timedelta(days=n), duration_min=54, status='finished')
            LessonRecording.objects.create(lesson=lesson, status='completed', ended_at=timezone.now(), file_name=f'missing{n}.webm')
        Lesson.objects.create(course=course, title='yozilmoqda', starts_at=timezone.now(), duration_min=10)
        rows = self.get('/system/recordings').json()
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]['lessonTitle'].startswith('Ingliz tili A1 — '), True)
        self.assertEqual((rows[0]['durationMinutes'], rows[0]['teacherName'], rows[0]['quality']), (54, 'Aziza Karimova', None))
        self.assertIsNone(rows[0]['sizeMb'])  # fayl bu serverda yo'q (MEDIA serverda)
        self.assertEqual(len(self.get('/system/recordings?limit=2').json()), 2)

    def test_size_when_the_file_is_on_this_server(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp, override_settings(RECORDINGS_DIR=Path(tmp)):
            (Path(tmp) / 'a.webm').write_bytes(b'0' * (3 * 1048576))
            course = self.give_courses()[0]
            lesson = Lesson.objects.create(course=course, title='D', starts_at=timezone.now(), duration_min=30, status='finished')
            LessonRecording.objects.create(lesson=lesson, status='completed', file_name='a.webm')
            self.assertEqual(self.get('/system/recordings').json()[0]['sizeMb'], 3.0)


class TicketFilesTests(Base):
    def setUp(self):
        super().setUp()
        self.ticket = SupportTicket.objects.create(user=self.student, subject='Yordam', number=1042)

    def reply(self, text='', **files):
        data = {'text': text, **files}
        return self.client.post(f'{P_}/support/tickets/{self.ticket.pk}/replies', data, format='multipart')

    def test_reply_with_image_and_voice(self):
        resp = self.reply('Mana', attachments=[SimpleUploadedFile('shot.png', PNG, 'image/png'),
                                                SimpleUploadedFile('voice.webm', b'\x1aE\xdf\xa3' + b'0' * 40, 'audio/webm')])
        self.assertEqual(resp.status_code, 200, resp.content)
        attachments = resp.json()['messages'][-1]['attachments']
        self.assertEqual([a['mime'] for a in attachments], ['image/png', 'audio/webm'])
        self.assertTrue(attachments[0]['url'].startswith('http://testserver/api/v1/support/attachments/'))
        listed = self.get('/support/tickets').json()[0]['messages'][-1]['attachments']
        self.assertEqual(len(listed), 2)

    def test_voice_only_reply_is_allowed_and_empty_reply_is_not(self):
        ok = self.reply('', attachments=[SimpleUploadedFile('v.m4a', b'\x00\x00\x00\x20ftypM4A ' + b'0' * 20, 'audio/mp4')])
        self.assertEqual(ok.status_code, 200, ok.content)
        self.assertEqual(self.reply('').status_code, 400)

    def test_fake_voice_and_unknown_types_are_rejected(self):
        self.assertEqual(self.reply('x', attachments=[SimpleUploadedFile('v.webm', b'not audio at all', 'audio/webm')]).status_code, 400)
        self.assertEqual(self.reply('x', attachments=[SimpleUploadedFile('run.exe', b'MZ' + b'0' * 20, 'application/octet-stream')]).status_code, 400)

    def test_json_reply_still_works(self):
        self.assertEqual(self.post(f'/support/tickets/{self.ticket.pk}/replies', {'text': 'Salom'}).status_code, 200)

    def test_users_still_cannot_upload_voice(self):
        from apps.support.views import _validate_attachments
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            _validate_attachments([SimpleUploadedFile('v.webm', b'\x1aE\xdf\xa3' + b'0' * 10)])


P_ = '/api/admin/v1'
