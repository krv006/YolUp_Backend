"""O'tgan vaqtga dars qo'shib yoki ko'chirib bo'lmaydi: bitta dars, bir nechta dars, haftalik jadval, tahrirlash, seriya."""
from datetime import datetime, timedelta
from unittest import mock

from django.utils import timezone

from .models import Lesson
from .tests_schedule_extras import ScheduleBase


class NoPastLessonsTests(ScheduleBase):
    def setUp(self):
        super().setUp()
        # 2026-12-19 (shanba) 15:00, Toshkent
        self.now = timezone.make_aware(datetime(2026, 12, 19, 15, 0))
        patcher = mock.patch('django.utils.timezone.now', return_value=self.now)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.url = '/api/v1/lessons/'

    def at(self, day, hour=10, minute=0):
        return timezone.make_aware(datetime(2026, 12, day, hour, minute))

    def post(self, url, body):
        return self.api(self.teacher).post(url, body, format='json')

    def patch(self, lesson, body, query=''):
        return self.api(self.teacher).patch(f'{self.url}{lesson.id}/{query}', body, format='json')

    def test_a_single_lesson(self):
        for value in (self.at(14), self.at(19, 14, 59)):
            for extra in ({}, {'recurrence': {'freq': 'weekly', 'weeks': 3, 'weekdays': [0]}}):
                resp = self.post(self.url, {'course': str(self.course.id), 'starts_at': value.isoformat(), **extra})
                self.assertEqual(resp.status_code, 400)
                self.assertIn('starts_at', resp.json()['error']['details'])
        # vaqt mintaqasiz yozilsa ham Toshkent vaqti deb olinadi
        self.assertEqual(self.post(self.url, {'course': str(self.course.id), 'starts_at': '2026-12-19T14:00:00'}).status_code, 400)
        self.assertEqual(Lesson.objects.count(), 0)
        self.assertEqual(self.post(self.url, {'course': str(self.course.id), 'starts_at': self.at(19, 16).isoformat()}).status_code, 201)

    def test_bulk_creates_nothing_when_one_is_in_the_past(self):
        resp = self.post(f'{self.url}bulk/', {'course': str(self.course.id), 'lessons': [
            {'title': 'A', 'starts_at': self.at(21).isoformat()}, {'title': 'B', 'starts_at': self.at(14).isoformat()}]})
        self.assertEqual((resp.status_code, Lesson.objects.count()), (400, 0))

    def test_weekly_schedule(self):
        body = {'days': [0, 5], 'start_time': '10:00', 'end_time': '11:00', 'weeks': 2}
        url = f'/api/v1/courses/{self.course.id}/schedule/'
        self.assertEqual(self.post(url, {**body, 'start_date': '2026-12-14'}).status_code, 400)
        self.assertEqual(self.post(url, {**body, 'start_date': '2026-12-19'}).status_code, 201)  # bugun 10:00 o'tib ketgan
        self.assertTrue(all(x.starts_at > self.now for x in Lesson.objects.all()))

    def test_a_lesson_cannot_be_moved_into_the_past(self):
        lesson = self.lesson(starts_at=self.at(22))
        for value in (self.at(14), self.at(19, 14)):
            resp = self.patch(lesson, {'starts_at': value.isoformat()})
            self.assertEqual(resp.status_code, 400)
            self.assertIn('starts_at', resp.json()['error']['details'])
        lesson.refresh_from_db()
        self.assertEqual(lesson.starts_at, self.at(22))
        self.assertEqual(self.patch(lesson, {'starts_at': self.at(23).isoformat()}).status_code, 200)

    def test_a_past_lesson_can_still_be_renamed_with_its_own_time(self):
        start = self.at(14) + timedelta(seconds=30)
        lesson = self.lesson(starts_at=start, status=Lesson.Status.FINISHED)
        self.assertEqual(self.patch(lesson, {'title': 'Kasr', 'starts_at': self.at(14).isoformat()}).status_code, 200)
        lesson.refresh_from_db()
        self.assertEqual((lesson.title, lesson.starts_at), ('Kasr', start))
        self.assertEqual(self.patch(lesson, {'starts_at': self.at(15).isoformat()}).status_code, 400)

    def test_moving_a_series_is_all_or_nothing(self):
        first, second, third = self.series()
        Lesson.objects.filter(pk=first.pk).update(starts_at=self.at(20))
        Lesson.objects.filter(pk=second.pk).update(starts_at=self.at(27))
        Lesson.objects.filter(pk=third.pk).update(starts_at=timezone.make_aware(datetime(2027, 1, 3, 10)))
        # ikkinchi darsni 3 kun orqaga: o'zi kelajakda qoladi, lekin birinchisi 17-sanaga tushardi
        resp = self.patch(second, {'starts_at': self.at(24).isoformat()}, '?scope=series')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(list(Lesson.objects.order_by('starts_at').values_list('starts_at', flat=True))[:2], [self.at(20), self.at(27)])
        self.assertEqual(self.patch(second, {'starts_at': self.at(27, 12).isoformat()}, '?scope=series').status_code, 200)
        first.refresh_from_db()
        self.assertEqual(first.starts_at, self.at(20, 12))
