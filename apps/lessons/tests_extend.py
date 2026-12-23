"""Jonli darsni uzaytirish: tugashiga 10 daqiqa qolganda o'qituvchiga so'rov, keyingi darslarni surish (2026-12-24)."""
from datetime import timedelta

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.lessons import services
from apps.lessons.models import Course, Enrollment, Lesson, LessonReminder
from apps.notifications.models import Notification


def make(username, role):
    user = User(username=username, role=role)
    user.set_password('StrongPass123!')
    user.save()
    return user


class Base(APITestCase):
    def setUp(self):
        self.teacher = make('ext_t', User.Role.TEACHER)
        self.student = make('ext_s', User.Role.STUDENT)
        self.course = self.make_course('Algebra', self.student)
        self.now = timezone.now().replace(microsecond=0)
        # 120 daqiqalik dars, tugashiga 8 daqiqa qolgan
        self.lesson = self.make_lesson(self.course, self.now - timedelta(minutes=112), status=Lesson.Status.LIVE,
                                       live_started_at=self.now - timedelta(minutes=112),
                                       first_live_at=self.now - timedelta(minutes=112))

    def make_course(self, title, *students, teacher=None):
        course = Course.objects.create(teacher=teacher or self.teacher, title=title)
        for student in students:
            Enrollment.objects.create(course=course, student=student, status=Enrollment.Status.APPROVED)
        return course

    def make_lesson(self, course, starts_at, **extra):
        extra.setdefault('duration_min', 120)
        return Lesson.objects.create(course=course, starts_at=starts_at, **extra)

    def end_of(self, lesson):
        return lesson.starts_at + timedelta(minutes=lesson.duration_min)

    def extend(self, data, user=None, lesson=None):
        client = APIClient()
        client.force_authenticate(user or self.teacher)
        with self.captureOnCommitCallbacks(execute=True):
            return client.post(f'/api/v1/lessons/{(lesson or self.lesson).pk}/extend/', data, format='json')

    def notes(self, kind, user):
        return Notification.objects.filter(kind=kind, recipients__user=user)


class ExtendTests(Base):
    def test_teacher_extends_live_lesson(self):
        response = self.extend({'minutes': 15})
        self.assertEqual(response.status_code, 200, response.data)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.duration_min, 135)
        self.assertEqual(response.data['duration_min'], 135)
        self.assertEqual(parse_datetime(response.data['ends_at']), self.end_of(self.lesson))
        self.assertEqual(response.data['shifted'], [])

    def test_only_live_lesson_can_be_extended(self):
        for status in (Lesson.Status.SCHEDULED, Lesson.Status.FINISHED, Lesson.Status.CANCELLED):
            Lesson.objects.filter(pk=self.lesson.pk).update(status=status)
            self.assertEqual(self.extend({'minutes': 10}).status_code, 400, status)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.duration_min, 120)

    def test_only_the_course_teacher(self):
        parent = make('ext_p', User.Role.PARENT)
        ParentChildLink.objects.create(parent=parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        other = make('ext_t2', User.Role.TEACHER)
        for user in (self.student, parent, other):
            self.assertIn(self.extend({'minutes': 10}, user=user).status_code, (403, 404), user.username)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.duration_min, 120)

    def test_wrong_minutes_are_rejected(self):
        for data in ({}, {'minutes': None}, {'minutes': ''}, {'minutes': 0}, {'minutes': -5}, {'minutes': 'o‘n'},
                     {'minutes': True}, {'minutes': [10]}, {'minutes': {'a': 1}}, {'minutes': 10 ** 12},
                     {'minutes': 10, 'current_duration_min': 'x'}):
            response = self.extend(data)
            self.assertEqual(response.status_code, 400, data)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.duration_min, 120)

    def test_total_duration_is_limited(self):
        self.assertEqual(self.extend({'minutes': 121}).status_code, 400)
        self.assertEqual(self.extend({'minutes': 120}).status_code, 200)
        self.assertEqual(self.extend({'minutes': 1}).status_code, 400)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.duration_min, 240)

    def test_repeated_tap_extends_once(self):
        next_lesson = self.make_lesson(self.make_course('Geometriya', self.student), self.end_of(self.lesson))
        data = {'minutes': 15, 'current_duration_min': 120}
        self.assertEqual(self.extend(data).status_code, 200)
        self.assertEqual(self.extend(data).status_code, 200)
        self.lesson.refresh_from_db()
        next_lesson.refresh_from_db()
        self.assertEqual(self.lesson.duration_min, 135)
        self.assertEqual(next_lesson.starts_at, self.end_of(self.lesson))
        self.assertEqual(self.notes('lesson.rescheduled', self.student).count(), 1)


class ShiftTests(Base):
    def test_back_to_back_lesson_is_shifted_and_group_is_told(self):
        pupil = make('ext_s2', User.Role.STUDENT)
        course = self.make_course('Geometriya', pupil)
        next_lesson = self.make_lesson(course, self.end_of(self.lesson))
        LessonReminder.objects.create(lesson=next_lesson, user=pupil)
        old_start = next_lesson.starts_at

        response = self.extend({'minutes': 15})

        self.assertEqual(response.status_code, 200, response.data)
        next_lesson.refresh_from_db()
        self.assertEqual(next_lesson.starts_at, old_start + timedelta(minutes=15))
        self.assertEqual([row['id'] for row in response.data['shifted']], [str(next_lesson.pk)])
        self.assertFalse(LessonReminder.objects.filter(lesson=next_lesson).exists())
        note = self.notes('lesson.rescheduled', pupil).get()
        self.assertIn("o'qituvchi tomonidan", note.description)
        self.assertIn(timezone.localtime(next_lesson.starts_at).strftime('%H:%M'), note.description)

    def test_lesson_after_a_break_is_not_shifted(self):
        later = self.make_lesson(self.course, self.end_of(self.lesson) + timedelta(minutes=30))
        old_start = later.starts_at
        self.assertEqual(self.extend({'minutes': 15}).data['shifted'], [])
        later.refresh_from_db()
        self.assertEqual(later.starts_at, old_start)

    def test_shift_cascades_to_following_lessons(self):
        second = self.make_lesson(self.course, self.end_of(self.lesson))
        third = self.make_lesson(self.course, self.end_of(second))
        starts = (second.starts_at, third.starts_at)
        response = self.extend({'minutes': 20})
        second.refresh_from_db()
        third.refresh_from_db()
        self.assertEqual((second.starts_at, third.starts_at), tuple(at + timedelta(minutes=20) for at in starts))
        self.assertEqual(len(response.data['shifted']), 2)

    def test_other_teachers_and_cancelled_lessons_stay(self):
        other = make('ext_t3', User.Role.TEACHER)
        foreign = self.make_lesson(self.make_course('Fizika', teacher=other), self.end_of(self.lesson))
        cancelled = self.make_lesson(self.course, self.end_of(self.lesson), status=Lesson.Status.CANCELLED)
        starts = (foreign.starts_at, cancelled.starts_at)
        self.extend({'minutes': 15})
        foreign.refresh_from_db()
        cancelled.refresh_from_db()
        self.assertEqual((foreign.starts_at, cancelled.starts_at), starts)


class EndingReminderTests(Base):
    def run_job(self, now=None):
        with self.captureOnCommitCallbacks(execute=True):
            return services.send_lesson_ending_reminders(now=now or self.now)

    def test_teacher_is_asked_once_ten_minutes_before_the_end(self):
        self.assertEqual(self.run_job(), 1)
        self.assertEqual(self.run_job(), 0)
        note = self.notes('lesson.ending_soon', self.teacher).get()
        self.assertIn('8 daqiqa', note.description)
        self.assertEqual(note.data['extend_options'], [10, 15, 20])
        self.assertEqual(note.data['lesson_id'], str(self.lesson.pk))
        self.assertFalse(self.notes('lesson.ending_soon', self.student).exists())

    def test_not_before_ten_minutes(self):
        self.assertEqual(self.run_job(now=self.now - timedelta(minutes=5)), 0)

    def test_only_live_lessons(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.FINISHED)
        self.assertEqual(self.run_job(), 0)

    def test_extending_arms_the_question_again(self):
        self.run_job()
        self.assertEqual(self.extend({'minutes': 10}).status_code, 200)
        self.assertEqual(self.run_job(), 0)
        self.assertEqual(self.run_job(now=self.now + timedelta(minutes=9)), 1)

    def test_job_is_scheduled_every_minute(self):
        from apps.core.management.commands import run_scheduler

        periods = {command: period for _name, command, _args, period in run_scheduler.JOBS}
        self.assertEqual(periods.get('send_lesson_ending_reminders'), 60)


class AutoFinishWithExtensionTests(Base):
    def test_extension_moves_the_automatic_finish(self):
        self.extend({'minutes': 20})
        # eski chegara: boshlanish + 120 + 30 = hozirdan 38 daqiqa keyin
        self.assertEqual(services.auto_finish_expired_lessons(now=self.now + timedelta(minutes=45)), 0)
        self.assertEqual(services.auto_finish_expired_lessons(now=self.now + timedelta(minutes=59)), 1)

    def test_rejoin_cannot_stretch_more_than_an_hour_past_the_duration(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(live_started_at=self.now)  # o'qituvchi qayta kirdi
        cap = self.lesson.first_live_at + timedelta(minutes=120 + 60)
        self.assertEqual(services.auto_finish_expired_lessons(now=cap - timedelta(minutes=1)), 0)
        self.assertEqual(services.auto_finish_expired_lessons(now=cap + timedelta(minutes=1)), 1)
