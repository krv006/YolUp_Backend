"""Backend auditi (2026-12-22): chat ruxsatlari, shikoyat holati va ochiq ulanishlar."""
from unittest.mock import patch

from django.db.models import QuerySet

from apps.accounts.models import ParentChildLink, User
from apps.homework.models import Assignment, Submission
from apps.lessons.models import Enrollment

from . import services, spam
from .models import ChatRoom, Message, MessageReaction, SpamReport
from .tests_contacts import BaseChatRules, make

Direct = ChatRoom.DirectStatus


class AuditBase(BaseChatRules):
    def setUp(self):
        super().setUp()
        self.room = ChatRoom.objects.create(
            kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student, direct_status=Direct.ACTIVE)

    def message(self, room=None, sender=None, **extra):
        return Message.objects.create(room=room or self.room, sender=sender or self.student, **{'text': 'Salom', **extra})


class EditPermissionTests(AuditBase):
    def edit(self, user, message):
        return self.api(user).patch(f'/api/v1/chat/messages/{message.id}/', {'text': 'yangi'}, format='json')

    def capability(self, user, message):
        rows = self.api(user).get(f'/api/v1/chat/rooms/{message.room_id}/messages/').json()
        rows = rows['results'] if isinstance(rows, dict) else rows
        return next(r for r in rows if r['id'] == str(message.id))['capabilities']['edit']

    def test_a_blocked_user_cannot_keep_writing_by_editing_old_messages(self):
        message = self.message()
        self.assertTrue(self.capability(self.student, message))
        self.assertEqual(self.edit(self.student, message).status_code, 200)
        ChatRoom.objects.filter(pk=self.room.pk).update(direct_status=Direct.BLOCKED, blocked_by=self.teacher)
        self.assertFalse(self.capability(self.student, message))
        self.assertEqual(self.edit(self.student, message).status_code, 403)

    def test_channel_members_still_edit_their_own_comments(self):
        channel = self.api(self.teacher).post(
            '/api/v1/chat/channels/', {'title': 'K', 'course_ids': [str(self.course.id)]}, format='json').data['id']
        room = ChatRoom.objects.get(pk=channel)
        post = self.message(room, self.teacher)
        self.assertEqual(self.edit(self.student, self.message(room, thread_root=post)).status_code, 200)


class ForwardAndReactionTests(AuditBase):
    def test_forwarded_messages_are_pushed_like_new_ones(self):
        message = self.message()
        with patch('apps.chat.push.schedule') as schedule, self.captureOnCommitCallbacks(execute=True):
            services.forward_messages(user=self.teacher, room_id=self.course.chat_room.id, message_ids=[str(message.id)])
        self.assertEqual(schedule.call_count, 1)

    def test_a_reaction_saved_by_a_parallel_request_is_not_an_error(self):
        message, first = self.message(), QuerySet.first
        MessageReaction.objects.create(message=message, user=self.student, emoji='👍')

        def stale(queryset):  # tekshiruv payti birinchi bosishning yozuvi hali ko'rinmagan edi
            return None if queryset.model is MessageReaction else first(queryset)
        with patch.object(QuerySet, 'first', stale):
            r = self.api(self.student).post(f'/api/v1/chat/messages/{message.id}/reactions/', {'emoji': '👍'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(MessageReaction.objects.filter(message=message).count(), 1)


class HomeworkCardTests(AuditBase):
    def send(self, **extra):
        a = Assignment.objects.create(course=self.course, title='V', **extra)
        return a, lambda: self.api(self.teacher).post(
            f'/api/v1/chat/rooms/{self.course.chat_room.id}/messages/', {'type': 'homework', 'assignment_id': str(a.id)}, format='json')

    def test_only_a_published_assignment_for_the_whole_group_is_posted(self):
        self.assertEqual(self.send(status=Assignment.Status.ACTIVE)[1]().status_code, 201)
        self.assertEqual(self.send(status=Assignment.Status.DRAFT)[1]().status_code, 400)
        personal, send = self.send(status=Assignment.Status.ACTIVE)
        personal.assigned_students.add(self.student)
        self.assertEqual(send().status_code, 400)

    def test_submissions_of_former_members_are_not_counted_on_the_card(self):
        assignment, send = self.send(status=Assignment.Status.ACTIVE)
        Submission.objects.create(assignment=assignment, student=self.student)
        former = make('former_s', User.Role.STUDENT)
        Submission.objects.create(assignment=assignment, student=former)
        card = send().json()['assignment']
        self.assertEqual(card['submitted_count'], 1)


class DirectAcceptTests(AuditBase):
    def test_accepting_a_parent_whose_child_left_lets_the_parent_answer(self):
        room = ChatRoom.objects.create(
            kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.stranger_parent, direct_status=Direct.PENDING)
        r = self.api(self.teacher).post('/api/v1/chat/rooms/direct/respond/', {'room_id': str(room.id), 'action': 'accept'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        sent = self.api(self.stranger_parent).post(f'/api/v1/chat/rooms/{room.id}/messages/', {'text': 'Rahmat'}, format='json')
        self.assertEqual(sent.status_code, 201, sent.content)


class SpamStateTests(AuditBase):
    def report(self, user):
        return spam.report_room(user=user, room_id=self.room.id, reason='other')

    def dismiss(self, report):
        spam.handle_report(admin=self.admin, report_id=report.id, action='dismiss')
        self.room.refresh_from_db()
        return self.room.direct_status

    def test_two_reports_restore_the_status_from_before_the_first_one(self):
        ChatRoom.objects.filter(pk=self.room.pk).update(direct_status=Direct.BLOCKED, blocked_by=self.teacher)
        first, second = self.report(self.teacher), self.report(self.student)
        self.assertEqual(self.dismiss(second), Direct.SPAM)  # birinchi shikoyat hali ko'rilmagan
        self.assertEqual(self.dismiss(first), Direct.BLOCKED)

    def test_the_order_of_dismissal_does_not_matter(self):
        ChatRoom.objects.filter(pk=self.room.pk).update(direct_status=Direct.PENDING)
        first, second = self.report(self.teacher), self.report(self.student)
        self.assertEqual(self.dismiss(first), Direct.SPAM)
        self.assertEqual(self.dismiss(second), Direct.PENDING)

    def test_a_confirmed_report_keeps_the_room_closed(self):
        first, second = self.report(self.teacher), self.report(self.student)
        spam.handle_report(admin=self.admin, report_id=first.id, action='resolve')
        self.assertEqual(self.dismiss(second), Direct.SPAM)
        spam.handle_report(admin=self.admin, report_id=first.id, action='unblock')
        self.room.refresh_from_db()
        self.assertEqual(self.room.direct_status, Direct.ACTIVE)

    def test_a_handled_report_from_the_past_does_not_change_a_later_one(self):
        old = self.report(self.teacher)
        self.dismiss(old)
        ChatRoom.objects.filter(pk=self.room.pk).update(direct_status=Direct.PENDING)
        self.assertEqual(self.dismiss(self.report(self.teacher)), Direct.PENDING)
        self.assertEqual(SpamReport.objects.filter(status='open').count(), 0)


class ChannelRemovalClosesSocketsTests(AuditBase):
    """Kanaldan chiqqan odamning OCHIQ ulanishi ham yopiladi (aks holda yangi postlar kelaverardi)."""

    def setUp(self):
        super().setUp()
        self.channel = self.api(self.teacher).post(
            '/api/v1/chat/channels/', {'title': 'K', 'course_ids': [str(self.course.id)]}, format='json').data['id']

    def removed(self, action):
        sent = []
        with patch('apps.chat.realtime._group_send', lambda layer, group, event: sent.append((group, event))):
            with self.captureOnCommitCallbacks(execute=True):
                action()
        return {e['user_id'] for g, e in sent if e['type'] == 'chat.member_removed' and g == f'chat_{self.channel}'}

    def ids(self, *users):
        return {str(u.id) for u in users}

    def test_removed_by_the_teacher(self):
        url = f'/api/v1/chat/channels/{self.channel}/members/{self.student.id}/'
        self.assertEqual(self.removed(lambda: self.api(self.teacher).delete(url)), self.ids(self.student, self.parent))

    def test_course_unlinked(self):
        url = f'/api/v1/chat/channels/{self.channel}/courses/{self.course.id}/'
        self.assertEqual(self.removed(lambda: self.api(self.teacher).delete(url)), self.ids(self.student, self.parent, self.classmate))

    def test_student_left_the_group(self):
        self.assertEqual(
            self.removed(lambda: Enrollment.objects.get(student=self.student).delete()), self.ids(self.student, self.parent))

    def test_parent_link_removed(self):
        self.assertEqual(self.removed(lambda: ParentChildLink.objects.get(parent=self.parent).delete()), self.ids(self.parent))


class NotificationTargetsTests(AuditBase):
    def test_inactive_users_get_no_group_notifications(self):
        from apps.notifications import services as notifications
        gone = make('c_gone', User.Role.STUDENT, is_active=False)
        Enrollment.objects.create(course=self.course, student=gone, status=Enrollment.Status.APPROVED)
        self.assertNotIn(gone.pk, {u.pk for u in notifications._resolve_course(self.course.id, False)})
        self.assertNotIn(gone.pk, {u.pk for u in notifications._resolve_group('users', [gone.pk, self.student.pk])})
