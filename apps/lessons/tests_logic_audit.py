"""Backend auditi (2026-12-22): dars vaqti ko'chishi, o'chirish, seriya va guruhga qo'shilish qoidalari."""
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.notifications.models import NotificationRecipient

from . import services
from .models import Course, Enrollment, Lesson, LessonReminder, ReminderPref


def make(username, role, **extra):
    return User.objects.create_user(username, password='x', role=role, is_approved=True, **extra)


class Base(APITestCase):
    def setUp(self):
        self.teacher, self.student = make('t', User.Role.TEACHER), make('s', User.Role.STUDENT)
        self.sibling, self.parent = make('s2', User.Role.STUDENT), make('p', User.Role.PARENT)
        self.course = Course.objects.create(teacher=self.teacher, title='A')
        for child in (self.student, self.sibling):
            Enrollment.objects.create(course=self.course, student=child, status=Enrollment.Status.APPROVED)
            ParentChildLink.objects.create(parent=self.parent, student=child, status=ParentChildLink.Status.APPROVED)
        self.start = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
        self.lesson = self.make_lesson()

    def make_lesson(self, **extra):
        return Lesson.objects.create(**{'course': self.course, 'title': 'D', 'starts_at': self.start, **extra})

    def api(self, user=None):
        client = APIClient()
        client.force_authenticate(user or self.teacher)
        return client

    def patch(self, data, query='', lesson=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.api().patch(f'/api/v1/lessons/{(lesson or self.lesson).id}/{query}', data, format='json')

    def count(self, user, kind):
        return NotificationRecipient.objects.filter(user=user, notification__kind=kind).count()


class RescheduleTests(Base):
    def moved(self, **delta):
        return {'starts_at': (self.start + timedelta(**delta)).isoformat()}

    def test_students_and_parents_are_told_about_the_new_time_once(self):
        self.assertEqual(self.patch(self.moved(hours=3)).status_code, 200)
        self.assertEqual([self.count(u, 'lesson.rescheduled') for u in (self.student, self.sibling, self.parent)], [1, 1, 1])

    def test_other_edits_are_silent(self):
        self.patch({'title': 'Yangi', 'starts_at': self.start.isoformat()})
        self.assertEqual(self.count(self.student, 'lesson.rescheduled'), 0)

    def test_reminders_are_sent_again_for_the_new_time(self):
        LessonReminder.objects.create(lesson=self.lesson, user=self.student)
        ReminderPref.objects.create(user=self.sibling, kind='lesson', target_id=self.lesson.id, sent_at=timezone.now())
        self.patch(self.moved(hours=3))
        self.assertFalse(LessonReminder.objects.exists())
        self.assertIsNone(ReminderPref.objects.get().sent_at)

    def test_a_moved_series_is_one_message(self):
        series = uuid.uuid4()
        Lesson.objects.filter(pk=self.lesson.pk).update(recurrence_id=series)
        second = self.make_lesson(recurrence_id=series, starts_at=self.start + timedelta(days=7))
        LessonReminder.objects.create(lesson=second, user=self.student)
        self.assertEqual(self.patch(self.moved(hours=1), '?scope=series').status_code, 200)
        self.assertEqual(self.count(self.student, 'lesson.rescheduled'), 1)
        self.assertFalse(LessonReminder.objects.exists())

    def test_the_time_of_a_started_or_finished_lesson_is_fixed(self):
        for value in (Lesson.Status.LIVE, Lesson.Status.FINISHED, Lesson.Status.CANCELLED):
            Lesson.objects.filter(pk=self.lesson.pk).update(status=value)
            self.assertEqual(self.patch(self.moved(hours=3)).status_code, 400, value)
            self.assertEqual(self.patch({'title': 'Nom', 'starts_at': self.start.isoformat()}).status_code, 200, value)

    def test_a_started_lesson_cannot_move_to_another_group(self):
        other = Course.objects.create(teacher=self.teacher, title='B')
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.FINISHED)
        self.assertEqual(self.patch({'course': str(other.id)}).status_code, 400)

    def test_series_edit_does_not_touch_lessons_already_moved_to_another_group(self):
        series, other = uuid.uuid4(), Course.objects.create(teacher=self.teacher, title='B')
        Lesson.objects.filter(pk=self.lesson.pk).update(recurrence_id=series)
        elsewhere = self.make_lesson(recurrence_id=series, course=other, title='Boshqa')
        self.patch({'title': 'Yangi'}, '?scope=series')
        elsewhere.refresh_from_db()
        self.assertEqual(elsewhere.title, 'Boshqa')


class DeleteTests(Base):
    def delete(self):
        with self.captureOnCommitCallbacks(execute=True):
            return self.api().delete(f'/api/v1/lessons/{self.lesson.id}/').status_code

    def test_deleting_an_upcoming_lesson_tells_everyone(self):
        self.assertEqual(self.delete(), 204)
        self.assertEqual([self.count(u, 'lesson_cancelled') for u in (self.student, self.parent)], [1, 1])

    def test_a_live_lesson_must_be_finished_first(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.LIVE)
        self.assertEqual(self.delete(), 400)

    def test_deleting_an_old_lesson_is_silent(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.FINISHED)
        self.assertEqual(self.delete(), 204)
        self.assertEqual(self.count(self.student, 'lesson_cancelled'), 0)


class MembershipTests(Base):
    def setUp(self):
        super().setUp()
        self.newbie = make('n', User.Role.STUDENT)

    def respond(self, enrollment, action):
        return self.api().post('/api/v1/courses/requests/respond/', {'enrollment_id': str(enrollment.id), 'action': action}, format='json')

    def test_a_declined_invitation_cannot_be_approved_by_the_teacher(self):
        row = Enrollment.objects.create(
            course=self.course, student=self.newbie, status=Enrollment.Status.DECLINED, invited_by=self.teacher)
        self.assertEqual(self.respond(row, 'approve').status_code, 400)
        row.refresh_from_db()
        self.assertEqual(row.status, Enrollment.Status.DECLINED)

    def test_a_member_is_not_removed_by_answering_an_old_request(self):
        row = Enrollment.objects.get(student=self.student)
        self.assertEqual(self.respond(row, 'decline').status_code, 400)
        self.assertEqual(self.respond(row, 'approve').status_code, 200)  # takroriy bosish xato emas

    def test_a_request_the_teacher_declined_by_mistake_can_still_be_approved(self):
        row = Enrollment.objects.create(course=self.course, student=self.newbie, status=Enrollment.Status.PENDING)
        self.assertEqual(self.respond(row, 'decline').status_code, 200)
        self.assertEqual(self.respond(row, 'approve').status_code, 200)

    def test_requests_of_closed_groups_are_not_listed(self):
        closed = Course.objects.create(teacher=self.teacher, title='Yopiq', is_active=False)
        Enrollment.objects.create(course=closed, student=self.newbie, status=Enrollment.Status.PENDING)
        body = self.api().get('/api/v1/courses/requests/').json()
        self.assertEqual(len(body['results'] if isinstance(body, dict) else body), 0)

    def join(self, **course):
        Course.objects.filter(pk=self.course.pk).update(invite_code='KOD12345', **course)
        with self.captureOnCommitCallbacks(execute=True):
            return services.join_by_code(student=self.newbie, code='KOD12345')['status']

    def test_a_waiting_request_is_approved_by_an_open_link(self):
        Enrollment.objects.create(course=self.course, student=self.newbie, status=Enrollment.Status.PENDING)
        self.assertEqual(self.join(invite_requires_approval=True), 'pending')
        self.assertEqual(self.join(invite_requires_approval=False), 'joined')
        self.assertEqual(self.count(self.teacher, 'member_joined'), 1)

    def test_the_teacher_learns_that_an_invited_student_joined_by_link(self):
        Enrollment.objects.create(
            course=self.course, student=self.newbie, status=Enrollment.Status.PENDING, invited_by=self.teacher)
        self.assertEqual(self.join(invite_requires_approval=True), 'joined')
        self.assertEqual(self.count(self.teacher, 'member_joined'), 1)

    def test_a_student_who_declined_an_invitation_may_still_use_the_link(self):
        row = Enrollment.objects.create(
            course=self.course, student=self.newbie, status=Enrollment.Status.DECLINED, invited_by=self.teacher)
        self.assertEqual(self.join(invite_requires_approval=True), 'pending')
        row.refresh_from_db()
        self.assertIsNone(row.invited_by)  # endi bu o'quvchining o'z so'rovi: o'qituvchi javob beradi
        Enrollment.objects.filter(pk=row.pk).update(status=Enrollment.Status.DECLINED, invited_by=self.teacher)
        self.assertEqual(self.join(invite_requires_approval=False), 'joined')


class ClubMembershipTests(Base):
    """Klub ham guruh: chiqarilgan a'zo va o'chirilgan klub guruhdagi bilan bir xil yakunlanadi."""

    def setUp(self):
        super().setUp()
        self.club = Course.objects.create(teacher=self.teacher, title='Klub', kind=Course.Kind.CLUB)
        Enrollment.objects.create(course=self.club, student=self.student, status=Enrollment.Status.APPROVED)
        self.meeting = self.make_lesson(course=self.club)

    def delete(self, path):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.api().delete(f'/api/v1/{path}')
        self.assertEqual(response.status_code, 204, response.content)

    def test_a_removed_member_leaves_the_live_room_and_the_chat_and_is_told(self):
        with patch('apps.lessons.services._leave_live_rooms') as leave, \
                patch('apps.chat.realtime.broadcast_member_removed') as chat:
            self.delete(f'clubs/{self.club.id}/members/{self.student.id}/')
        leave.assert_called_once_with(self.club.id, self.student.id)
        chat.assert_called_once_with(self.club.id, self.student.id)
        self.assertEqual(self.count(self.student, 'enrollment.removed'), 1)

    def test_a_deleted_club_leaves_nothing_behind(self):
        Lesson.objects.filter(pk=self.meeting.pk).update(status=Lesson.Status.LIVE, room_name='r')
        with patch('apps.live.services.end_room') as end:
            self.delete(f'clubs/{self.club.id}/')
        end.assert_called_once()
        self.assertFalse(Enrollment.objects.filter(course_id=self.club.id).exists())
        self.assertFalse(Lesson.objects.filter(pk=self.meeting.pk).exists())
        ids = [row['id'] for row in self.api(self.student).get('/api/v1/lessons/').json()['results']]
        self.assertNotIn(str(self.meeting.id), ids)

    def test_a_pending_member_added_by_the_teacher_is_told(self):
        Enrollment.objects.create(course=self.club, student=self.sibling, status=Enrollment.Status.PENDING)
        with self.captureOnCommitCallbacks(execute=True):
            self.api().post(f'/api/v1/clubs/{self.club.id}/members/', {'student_ids': [str(self.sibling.id)]}, format='json')
        self.assertEqual(self.count(self.sibling, 'club_added'), 1)

    def test_the_club_name_must_be_text(self):
        for bad in ({'a': 1}, ['x']):
            response = self.api().patch(f'/api/v1/clubs/{self.club.id}/', {'title': bad}, format='json')
            self.assertEqual(response.status_code, 400, bad)


class DeletedGroupNoticeTests(Base):
    def test_members_and_parents_are_told_once(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.api().delete(f'/api/v1/courses/{self.course.id}/').status_code, 204)
        self.assertEqual([self.count(u, 'course_deleted') for u in (self.student, self.sibling, self.parent)], [1, 1, 1])


class MoveToAnotherGroupTests(Base):
    def test_the_old_groups_quiz_and_homework_stay_with_the_old_group(self):
        from apps.homework.models import Assignment
        from apps.quizzes.models import Quiz

        quiz = Quiz.objects.create(course=self.course, author=self.teacher, topic='T', lesson=self.lesson)
        homework = Assignment.objects.create(course=self.course, author=self.teacher, title='V', lesson=self.lesson)
        other = Course.objects.create(teacher=self.teacher, title='B')
        self.assertEqual(self.patch({'course': str(other.id)}).status_code, 200)
        quiz.refresh_from_db(), homework.refresh_from_db()
        self.assertEqual((quiz.lesson_id, homework.lesson_id), (None, None))
        self.assertEqual((quiz.course_id, homework.course_id), (self.course.id, self.course.id))


class UnapprovedTeacherTests(Base):
    def test_reads_nothing_until_approved(self):
        self.teacher.is_approved = False
        self.teacher.save()
        day = self.start.date().isoformat()
        for path in ('courses/', f'courses/{self.course.id}/', 'lessons/', f'lessons/{self.lesson.id}/',
                     f'schedule/?from={day}&to={day}'):
            self.assertEqual(self.api().get(f'/api/v1/{path}').status_code, 403, path)


class VideoRangeTests(APITestCase):
    def test_a_backwards_range_is_ignored(self):
        import tempfile
        from pathlib import Path

        from django.test import RequestFactory

        from .views import _ranged_video_response

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'a.mp4'
            path.write_bytes(b'x' * 1000)
            response = _ranged_video_response(RequestFactory().get('/', HTTP_RANGE='bytes=500-100'), path)
            self.assertEqual((response.status_code, response['Content-Length']), (200, '1000'))
            response.close()
