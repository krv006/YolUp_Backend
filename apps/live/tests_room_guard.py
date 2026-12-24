"""LiveKit tokeni o'zi bekor bo'lmaydi: keshdagi token bilan qaytgan, haqqi yo'q odam xonadan chiqariladi."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.core.management.commands.run_scheduler import JOBS
from apps.lessons.models import Course, Enrollment, Lesson, LessonBan
from apps.live import room_guard
from apps.voice.models import VoiceHand, VoiceRoom, VoiceRoomJoinRequest


class FakeRoomService:
    """LiveKit serverining o'rnida: xonalar va ichidagilar, nima chiqarilgani va yopilgani."""

    def __init__(self, rooms, down=False, can_publish=True):
        self.rooms, self.down, self.can_publish = rooms, down, can_publish
        self.removed, self.deleted, self.muted = [], [], []

    async def list_rooms(self, request):
        if self.down:
            raise ConnectionError('livekit down')
        return SimpleNamespace(rooms=[SimpleNamespace(name=n, num_participants=len(p)) for n, p in self.rooms.items()])

    async def list_participants(self, request):
        permission = SimpleNamespace(can_publish=self.can_publish)
        return SimpleNamespace(participants=[SimpleNamespace(identity=i, permission=permission) for i in self.rooms[request.room]])

    async def remove_participant(self, request):
        self.removed.append((request.room, request.identity))

    async def update_participant(self, request):
        self.muted.append((request.room, request.identity, request.permission.can_publish))

    async def delete_room(self, request):
        self.deleted.append(request.room)


class RoomGuardBase(TestCase):
    def setUp(self):
        self.teacher = self.user('rg_t', User.Role.TEACHER, is_approved=True)
        self.member = self.user('rg_member')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        self.enroll(self.member)

    def user(self, name, role=User.Role.STUDENT, **extra):
        return User.objects.create_user(username=name, password='x', role=role, **extra)

    def enroll(self, student, status=Enrollment.Status.APPROVED):
        Enrollment.objects.create(course=self.course, student=student, status=status)

    def run_guard(self, rooms, down=False, can_publish=True):
        service = FakeRoomService(rooms, down, can_publish)

        class Client:
            def __init__(self, **kwargs):
                self.room = service

            async def aclose(self):
                pass

        with patch('apps.live.room_guard.LiveKitAPI', Client):
            count = room_guard.remove_uninvited()
        return service, count


class LessonRoomGuardTests(RoomGuardBase):
    def setUp(self):
        super().setUp()
        self.lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), status=Lesson.Status.LIVE)

    def inside(self, *users, extra=()):
        return {self.lesson.room_name: [f'user-{u.id}' for u in users] + list(extra)}

    def removed_ids(self, service):
        return {identity for _room, identity in service.removed}

    def test_banned_student_is_removed_and_others_stay(self):
        banned = self.user('rg_banned')
        self.enroll(banned)
        LessonBan.objects.create(lesson=self.lesson, student=banned, banned_by=self.teacher)

        with self.assertLogs('apps', 'WARNING'):
            service, count = self.run_guard(self.inside(self.teacher, self.member, banned, extra=['EG_recorder']))

        self.assertEqual(service.removed, [(self.lesson.room_name, f'user-{banned.id}')])
        self.assertEqual(count, 1)

    def test_people_without_approved_membership_are_removed(self):
        stranger, pending = self.user('rg_stranger'), self.user('rg_pending')
        self.enroll(pending, Enrollment.Status.PENDING)
        left = self.user('rg_left')
        self.enroll(left)
        Enrollment.objects.filter(course=self.course, student=left).delete()

        with self.assertLogs('apps', 'WARNING'):
            service, _count = self.run_guard(self.inside(self.teacher, self.member, stranger, pending, left))

        self.assertEqual(self.removed_ids(service), {f'user-{u.id}' for u in (stranger, pending, left)})

    def test_deactivated_account_is_removed(self):
        User.objects.filter(pk=self.member.pk).update(is_active=False)

        with self.assertLogs('apps', 'WARNING'):
            service, _count = self.run_guard(self.inside(self.teacher, self.member))

        self.assertEqual(self.removed_ids(service), {f'user-{self.member.id}'})

    def test_rooms_and_identities_we_do_not_own_are_left_alone(self):
        rooms = {
            'somebody-else': ['user-1'], 'lesson-000000000000': ['user-1'], 'voice-not-a-uuid': ['user-1'],
            self.lesson.room_name: ['user-not-a-uuid', 'EG_abc', ''],
        }

        service, count = self.run_guard(rooms)

        self.assertEqual((service.removed, service.deleted, count), ([], [], 0))

    def test_unreachable_media_server_is_not_an_error(self):
        service, count = self.run_guard(self.inside(self.member), down=True)

        self.assertEqual((service.removed, count), ([], 0))


class VoiceRoomGuardTests(RoomGuardBase):
    def voice(self, **extra):
        extra.setdefault('status', VoiceRoom.Status.LIVE)
        return VoiceRoom.objects.create(course=self.course, created_by=self.teacher, **extra)

    def inside(self, room, *users):
        return {room.room_name: [f'user-{u.id}' for u in users]}

    def test_removed_member_is_removed_from_voice(self):
        room = self.voice(access_mode=VoiceRoom.AccessMode.OPEN)
        stranger = self.user('rg_stranger')

        with self.assertLogs('apps', 'WARNING'):
            service, _count = self.run_guard(self.inside(room, self.teacher, self.member, stranger))

        self.assertEqual(service.removed, [(room.room_name, f'user-{stranger.id}')])

    def test_invite_only_room_keeps_only_approved_members(self):
        room = self.voice(access_mode=VoiceRoom.AccessMode.INVITE_ONLY)
        approved = self.user('rg_approved')
        self.enroll(approved)
        VoiceRoomJoinRequest.objects.create(room=room, user=approved, status=VoiceRoomJoinRequest.Status.APPROVED)

        with self.assertLogs('apps', 'WARNING'):
            service, _count = self.run_guard(self.inside(room, self.teacher, approved, self.member))

        self.assertEqual(service.removed, [(room.room_name, f'user-{self.member.id}')])

    def test_reopened_closed_room_is_deleted(self):
        room = self.voice(status=VoiceRoom.Status.ENDED, ended_at=timezone.now())

        with self.assertLogs('apps', 'WARNING'):
            service, count = self.run_guard(self.inside(room, self.member))

        self.assertEqual((service.deleted, service.removed, count), ([room.room_name], [], 1))


class RoomGuardScheduleTests(TestCase):
    def test_scheduler_runs_the_guard_often(self):
        periods = {command: period for _label, command, _args, period in JOBS}

        self.assertLessEqual(periods.get('enforce_room_access', 10 ** 9), 30)


class VoiceSpeakGuardTests(RoomGuardBase):
    """"Qo'l ko'tarib gapirish" xonasida eski (gapirishga ruxsatli) token bilan qaytgan o'quvchining mikrofoni yopiladi."""

    def setUp(self):
        super().setUp()
        self.speaker = self.user('rg_speaker')
        self.enroll(self.speaker)
        self.room = VoiceRoom.objects.create(
            course=self.course, created_by=self.teacher, status=VoiceRoom.Status.LIVE, speak_mode=VoiceRoom.SpeakMode.RAISE_HAND,
        )
        VoiceHand.objects.create(room=self.room, user=self.speaker, status=VoiceHand.Status.ALLOWED)

    def occupants(self, *users):
        return {self.room.room_name: [f'user-{u.id}' for u in users]}

    def test_only_students_without_permission_are_muted(self):
        service, count = self.run_guard(self.occupants(self.teacher, self.member, self.speaker))
        self.assertEqual(service.muted, [(self.room.room_name, f'user-{self.member.id}', False)])
        self.assertEqual((service.removed, count), ([], 1))

    def test_listener_is_left_alone(self):
        service, count = self.run_guard(self.occupants(self.member), can_publish=False)
        self.assertEqual((service.muted, count), ([], 0))

    def test_open_room_is_left_alone(self):
        VoiceRoom.objects.filter(pk=self.room.pk).update(speak_mode=VoiceRoom.SpeakMode.OPEN)
        service, count = self.run_guard(self.occupants(self.member))
        self.assertEqual((service.muted, count), ([], 0))
