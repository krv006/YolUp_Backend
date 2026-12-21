"""Ovozli xona mantig'i: yopish, guruhdan chiqish, eskirgan xonalar, qo'l ko'tarish (2026-12-22 tekshiruvi)."""
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import User

from .models import VoiceRoom, VoiceRoomParticipant
from .tests import VoiceRoomTestBase

STALE = 'apps.voice.management.commands.close_stale_voice_rooms.LiveKitAPI'


class VoiceRoomLogicTests(VoiceRoomTestBase):
    def setUp(self):
        super().setUp()
        self.room = VoiceRoom.objects.get(pk=self.create_room(self.teacher_token).json()['id'])
        self.student = User.objects.get(username='v_student')

    def livekit(self):
        patcher = patch('apps.voice.services.LiveKitAPI')
        mock_cls = patcher.start()
        self.addCleanup(patcher.stop)
        client = mock_cls.return_value
        client.room.delete_room = AsyncMock()
        client.room.remove_participant = AsyncMock()
        client.aclose = AsyncMock()
        return client

    def join(self, token):
        self.auth(token)
        return self.client.post(f'/api/v1/voice-rooms/{self.room.id}/join/')

    def stale_job(self):
        with patch(STALE) as mock_cls:
            mock_cls.return_value.room.list_participants = AsyncMock(return_value=type('R', (), {'participants': []})())
            mock_cls.return_value.aclose = AsyncMock()
            call_command('close_stale_voice_rooms', verbosity=0)
        self.room.refresh_from_db()
        return self.room.status

    def test_closing_the_room_disconnects_everyone(self):
        client = self.livekit()
        self.auth(self.teacher_token)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(f'/api/v1/voice-rooms/{self.room.id}/close/').status_code, 200)
        self.assertEqual(client.room.delete_room.await_args.args[0].room, self.room.room_name)

    def test_livekit_being_down_does_not_block_closing(self):
        self.livekit().room.delete_room.side_effect = ConnectionError('down')
        self.auth(self.teacher_token)
        with self.assertLogs('apps', level='WARNING'), self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(f'/api/v1/voice-rooms/{self.room.id}/close/').status_code, 200)

    def test_a_student_removed_from_the_group_leaves_the_voice_room(self):
        self.assertEqual(self.join(self.student_token).status_code, 200)
        client = self.livekit()
        self.auth(self.teacher_token)
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(f'/api/v1/courses/{self.course_id}/unenroll/', {'student_id': str(self.student.id)})
        self.assertLess(resp.status_code, 300, resp.content)
        self.assertEqual(client.room.remove_participant.await_args.args[0].identity, f'user-{self.student.id}')
        self.assertFalse(VoiceRoomParticipant.objects.filter(user=self.student, left_at__isnull=True).exists())

    def test_a_room_opened_a_moment_ago_is_not_treated_as_stale(self):
        self.assertEqual(self.stale_job(), 'live')

    def test_a_scheduled_room_nobody_started_stops_blocking_the_group(self):
        VoiceRoom.objects.filter(pk=self.room.pk).update(
            status='scheduled', started_at=None, scheduled_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(self.stale_job(), 'scheduled')
        VoiceRoom.objects.filter(pk=self.room.pk).update(scheduled_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(self.stale_job(), 'ended')

    def test_hands_need_an_approved_request_in_an_invite_only_room(self):
        VoiceRoom.objects.filter(pk=self.room.pk).update(access_mode='invite_only')
        self.auth(self.student_token)
        self.assertEqual(self.client.post(f'/api/v1/voice-rooms/{self.room.id}/raise-hand/').status_code, 403)
