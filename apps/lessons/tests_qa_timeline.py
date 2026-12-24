"""Mobil QA (2026-12-24, production) hisobotidagi voqealarni aynan o'sha vaqtlarda takrorlash (2-5 bandlar).

Ilova darsga qaytganda `live/token/` so'ramaydi (token keshda): faqat xonada turib har 30 soniyada `client-health` yuboradi.
"""
from datetime import datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.core.cache import cache
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import ParentChildLink, User

from .models import AttentionCheck, Lesson
from .tests_recording_recovery import RecordingBase, make

TASHKENT = dt_timezone(timedelta(hours=5))


def at(hour, minute, second=0, day=24):
    return datetime(2026, 12, day, hour, minute, second, tzinfo=TASHKENT)


class TimelineBase(RecordingBase):
    def setUp(self):
        cache.clear()
        self.clock = at(20, 0, day=20)  # guruhga qabul qilish darsdan ancha oldin
        for patcher in (
            mock.patch('django.utils.timezone.now', side_effect=lambda: self.clock),
            mock.patch.object(SimpleRateThrottle, 'timer', lambda _throttle: self.clock.timestamp()),
            mock.patch('apps.live.services._merge_executor.submit'),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        super().setUp()
        self.parent = make('qa_p', User.Role.PARENT)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.SCHEDULED, starts_at=at(0, 15))

    def call(self, user, moment, method, path, body=None, expected=(200, 201, 204), **options):
        self.clock = moment
        response = getattr(self.api(user), method)(f'/api/v1/{path}', body, **options)
        self.assertIn(response.status_code, expected, response.content)
        return response.json() if response.content else None

    def token(self, user, moment):
        self.call(user, moment, 'post', 'live/token/', {'lesson_id': str(self.lesson.id)}, format='json')


class AttendanceTimelineTests(TimelineBase):
    def heartbeats(self, first, last):
        moment = first
        while moment <= last:
            self.call(self.student, moment, 'post', f'live/lesson/{self.lesson.id}/client-health/', {'tracks': []}, format='json')
            moment += timedelta(seconds=30)

    def parent_row(self, moment):
        return self.call(self.parent, moment, 'get', 'attendance/', {'student': str(self.student.id)})['results'][0]

    def join_leave_and_come_back(self):
        self.token(self.teacher, at(0, 15, 30))
        self.token(self.student, at(0, 16, 6))
        AttentionCheck.objects.filter(lesson=self.lesson).delete()  # tasodifiy jadval o'rniga hisobotdagi vaqtlar
        for due in (at(0, 27), at(0, 36), at(0, 45, 57)):
            AttentionCheck.objects.create(lesson=self.lesson, student=self.student, due_at=due)
        self.call(self.student, at(0, 38, 21), 'post', 'live/leave/', {'lesson_id': str(self.lesson.id)}, format='json')
        self.heartbeats(at(0, 39, 2), at(0, 43, 2))

    def finish(self, moment):
        self.call(self.teacher, moment, 'post', f'lessons/{self.lesson.id}/finish/', {}, format='json')

    def test_the_parent_report_counts_the_student_who_came_back_until_the_end(self):
        self.join_leave_and_come_back()
        row = self.parent_row(at(0, 43, 7))
        self.assertEqual((row['joined_at'][:19], row['left_at']), ('2026-12-24T00:16:06', None))
        self.assertEqual((row['attention_total'], row['attention_answered']), (2, 0))  # uchinchisi hali so'ralmagan
        self.heartbeats(at(0, 43, 32), at(0, 48, 2))
        self.finish(at(0, 48, 20))
        row = self.parent_row(at(0, 49))
        self.assertEqual((row['left_at'][:19], row['minutes']), ('2026-12-24T00:48:20', 32))
        self.assertEqual(row['attention_total'], 3)

    def test_a_check_still_ahead_when_the_lesson_ends_is_never_counted(self):
        self.join_leave_and_come_back()
        self.finish(at(0, 44))
        self.assertEqual(self.parent_row(at(1, 0))['attention_total'], 2)


class BeganAtTimelineTests(TimelineBase):
    def page(self, moment):
        return self.call(self.student, moment, 'get', f'lessons/{self.lesson.id}/')

    def test_the_timer_start_does_not_move_when_the_teacher_comes_back(self):
        self.assertIsNone(self.page(at(0, 15))['began_at'])
        self.token(self.teacher, at(0, 15, 30))
        self.token(self.student, at(0, 16, 6))
        self.assertEqual(self.page(at(0, 16, 10))['began_at'][:19], '2026-12-24T00:15:30')
        self.token(self.teacher, at(0, 40))
        self.assertEqual(self.page(at(0, 43))['began_at'][:19], '2026-12-24T00:15:30')


class LostChunksTimelineTests(TimelineBase):
    def upload(self, moment, kind, index):
        self.clock = moment
        response = self.send(kind, b'x', session='phone', index=index, started_at=at(0, 57, 53).isoformat())
        self.assertEqual(response.status_code, 204, response.content)

    def test_the_recording_says_how_much_never_arrived(self):
        """00:57:53-01:03 yuklash xatosi: audio 0-3 va video 0-2 serverga umuman yetmadi."""
        self.token(self.teacher, at(0, 15, 30))
        self.upload(at(1, 4, 25), 'video', 3)
        self.upload(at(1, 6, 23), 'video', 4)
        self.upload(at(1, 6, 23), 'audio', 4)
        self.call(self.teacher, at(1, 6, 24), 'post', f'lessons/{self.lesson.id}/finish/', {}, format='json')
        for kind in ('audio', 'video'):
            self.call(self.teacher, at(1, 6, 25), 'post', f'lessons/{self.lesson.id}/recording/{kind}/finalize/')
        body = self.call(self.student, at(1, 6, 55), 'get', f'lessons/{self.lesson.id}/recording/')
        self.assertTrue(body['incomplete'])
        self.assertEqual(body['missing_chunks'], {'video': 3, 'audio': 4})
