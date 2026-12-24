"""Ovozli xonaga taklif qilish va xona hodisalari haqidagi bildirishnomalar (2026-12-22)."""
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from apps.accounts.models import User
from apps.notifications.models import NotificationRecipient

from .models import VoiceRoom, VoiceRoomJoinRequest, VoiceRoomParticipant
from .tests import VoiceRoomTestBase


class VoiceBase(VoiceRoomTestBase):
    def setUp(self):
        super().setUp()
        self.teacher = User.objects.get(username='v_teacher')
        self.student = User.objects.get(username='v_student')
        self.other = User.objects.get(username='v_student2')
        self.outsider = User.objects.get(username='v_outsider')

    def kinds(self, user):
        return list(NotificationRecipient.objects.filter(user=user, notification__kind__startswith='voice.')
                    .order_by('created_at').values_list('notification__kind', flat=True))

    def post(self, room_id, path, body=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(f'/api/v1/voice-rooms/{room_id}/{path}/', body or {}, format='json')

    def create_room(self, token, **extra):
        with self.captureOnCommitCallbacks(execute=True):
            return super().create_room(token, **extra)


class VoiceInviteTests(VoiceBase):
    def test_invited_member_enters_an_invite_only_room_without_asking(self):
        room = self.create_room(self.teacher_token, access_mode='invite_only').json()['id']
        resp = self.post(room, 'invite', {'user_ids': [str(self.student.id)]})
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json(), {'invited': [str(self.student.id)]})
        self.assertIn('voice.invited', self.kinds(self.student))
        self.assertNotIn('voice.invited', self.kinds(self.other))
        self.auth(self.student_token)
        self.assertEqual(self.post(room, 'join').status_code, 200)
        self.auth(self.other_student_token)
        self.assertEqual(self.post(room, 'join').status_code, 403)

    def test_invite_accepts_a_waiting_request(self):
        room = self.create_room(self.teacher_token, access_mode='invite_only').json()['id']
        self.auth(self.student_token)
        self.post(room, 'request-join')
        self.auth(self.teacher_token)
        self.post(room, 'invite', {'user_ids': [str(self.student.id)]})
        self.assertEqual(VoiceRoomJoinRequest.objects.get().status, 'approved')

    def test_only_the_host_invites_and_only_group_members(self):
        room = self.create_room(self.teacher_token, access_mode='invite_only').json()['id']
        resp = self.post(room, 'invite', {'user_ids': [str(self.student.id), str(self.outsider.id)]})
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn('user_ids', resp.json()['error']['details'])
        self.assertFalse(VoiceRoomJoinRequest.objects.exists())
        self.auth(self.student_token)
        self.assertEqual(self.post(room, 'invite', {'user_ids': [str(self.other.id)]}).status_code, 403)

    def test_bad_input_is_a_400(self):
        room = self.create_room(self.teacher_token).json()['id']
        for bad in (None, [], 'abc', ['abc'], [None], [1], {'a': 1}, [str(self.student.id)] * 501):
            resp = self.post(room, 'invite', {'user_ids': bad})
            self.assertEqual(resp.status_code, 400, (bad if len(str(bad)) < 50 else 'long', resp.content))

    def test_ended_room_takes_no_invites(self):
        room = self.create_room(self.teacher_token).json()['id']
        self.post(room, 'close')
        self.assertEqual(self.post(room, 'invite', {'user_ids': [str(self.student.id)]}).status_code, 400)

    def test_invitable_lists_group_members_with_their_state(self):
        room = self.create_room(self.teacher_token, access_mode='invite_only').json()['id']
        self.post(room, 'invite', {'user_ids': [str(self.student.id)]})
        self.auth(self.student_token)
        self.post(room, 'join')
        self.assertEqual(self.client.get(f'/api/v1/voice-rooms/{room}/invitable/').status_code, 403)
        self.auth(self.teacher_token)
        rows = {r['id']: r for r in self.client.get(f'/api/v1/voice-rooms/{room}/invitable/').json()}
        self.assertEqual(set(rows), {str(self.student.id), str(self.other.id)})
        self.assertEqual((rows[str(self.student.id)]['request_status'], rows[str(self.student.id)]['is_inside']), ('approved', True))
        self.assertEqual((rows[str(self.other.id)]['request_status'], rows[str(self.other.id)]['is_inside']), (None, False))
        found = self.client.get(f'/api/v1/voice-rooms/{room}/invitable/?q=student2').json()
        self.assertEqual([r['id'] for r in found], [str(self.other.id)])

    def test_room_shows_my_own_request_status(self):
        room = self.create_room(self.teacher_token, access_mode='invite_only').json()['id']
        self.auth(self.student_token)
        url = f'/api/v1/voice-rooms/{room}/'
        self.assertEqual((self.client.get(url).json()['my_request_status'], self.client.get(url).json()['can_join']), (None, False))
        self.post(room, 'request-join')
        self.assertEqual(self.client.get(url).json()['my_request_status'], 'pending')
        self.auth(self.teacher_token)
        self.assertTrue(self.client.get(url).json()['can_join'])


class VoiceNotificationTests(VoiceBase):
    def test_group_learns_that_a_room_opened(self):
        self.create_room(self.teacher_token, title='Speaking')
        self.assertEqual(self.kinds(self.student), ['voice.opened'])
        self.assertEqual(self.kinds(self.teacher), [])
        self.assertEqual(self.kinds(self.outsider), [])

    def test_scheduled_room_is_announced_and_again_when_it_starts(self):
        at = (timezone.now() + timedelta(hours=2)).isoformat()
        room = self.create_room(self.teacher_token, scheduled_at=at).json()['id']
        self.assertEqual(self.kinds(self.student), ['voice.scheduled'])
        self.post(room, 'join')
        self.assertEqual(self.kinds(self.student), ['voice.scheduled', 'voice.opened'])

    def test_request_and_answer_reach_the_other_side_once(self):
        room = self.create_room(self.teacher_token, access_mode='invite_only').json()['id']
        self.auth(self.student_token)
        self.post(room, 'request-join')
        self.post(room, 'request-join')
        self.assertEqual(self.kinds(self.teacher), ['voice.join_requested'])
        request_id = VoiceRoomJoinRequest.objects.get().id
        self.auth(self.teacher_token)
        self.post(room, f'requests/{request_id}/approve')
        self.post(room, f'requests/{request_id}/approve')
        self.assertEqual(self.kinds(self.student), ['voice.opened', 'voice.request_approved'])

    def test_denying_an_approved_member_takes_them_out(self):
        room = self.create_room(self.teacher_token, access_mode='invite_only').json()['id']
        self.post(room, 'join')
        self.post(room, 'invite', {'user_ids': [str(self.student.id)]})
        self.auth(self.student_token)
        self.post(room, 'join')
        self.auth(self.teacher_token)
        with patch('apps.voice.services._livekit') as livekit:
            self.post(room, f'requests/{VoiceRoomJoinRequest.objects.get().id}/deny')
        self.assertFalse(VoiceRoomParticipant.objects.filter(user=self.student, left_at__isnull=True).exists())
        self.assertEqual(livekit.call_args.args[1], 'remove_participant')
        self.assertEqual(VoiceRoom.objects.get().status, 'live')

    def test_request_of_an_ended_room_cannot_be_answered(self):
        room = self.create_room(self.teacher_token, access_mode='invite_only').json()['id']
        self.auth(self.student_token)
        self.post(room, 'request-join')
        self.auth(self.teacher_token)
        self.post(room, 'close')
        resp = self.post(room, f'requests/{VoiceRoomJoinRequest.objects.get().id}/approve')
        self.assertEqual(resp.status_code, 400, resp.content)

    def test_schedule_has_an_upper_bound(self):
        at = (timezone.now() + timedelta(days=4000)).isoformat()
        resp = self.create_room(self.teacher_token, scheduled_at=at)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('scheduled_at', resp.json()['error']['details'])

    def test_voice_kinds_have_their_own_titles(self):
        from apps.notifications.serializers import KIND_TITLES

        for kind in ('opened', 'scheduled', 'invited', 'join_requested', 'request_approved', 'request_denied'):
            self.assertIn(f'voice.{kind}', KIND_TITLES)

    def test_opening_a_room_pushes_to_the_phones_of_the_group(self):
        with patch('apps.notifications.services.send_mobile_push') as mobile:
            self.create_room(self.teacher_token, title='Speaking')
        notification, recipients = mobile.call_args.args
        self.assertEqual(notification.kind, 'voice.opened')
        self.assertIn(self.student.pk, [u.pk for u in recipients])
