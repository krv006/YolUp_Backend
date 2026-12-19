"""O'qituvchi o'quvchi ekranini so'raydi: ko'rish va masofadan boshqarish (2026-12-20)."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone
from livekit.protocol.models import TrackSource

from apps.accounts.models import User
from apps.lessons import services as lesson_services
from apps.lessons.models import Attendance, Lesson, ScreenAccess

from .tests_media_control import FakeRoom, MediaBase, fake_livekit, make, participant


class ScreenAccessTests(MediaBase):
    def setUp(self):
        super().setUp()
        for s in (self.s1, self.s2):
            Attendance.objects.create(lesson=self.lesson, student=s, joined_at=timezone.now())
        self.fake = FakeRoom([participant(self.uid(self.s1), [TrackSource.MICROPHONE]), participant(self.uid(self.s2), [])])

        async def get_participant(request):
            return next(p for p in self.fake.participants if p.identity == request.identity)

        self.fake.get_participant = get_participant
        self.sent = []
        for target, value in (
            ('apps.live.services.LiveKitAPI', fake_livekit(self.fake)),
            ('apps.board.realtime.send_to_user', lambda lesson_id, user_id, event: self.sent.append((user_id, event))),
        ):
            patcher = mock.patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def call(self, user, url, body=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.api(user).post(f'/api/v1/live/{url}', body or {}, format='json')

    def ask(self, user=None, student=None, **body):
        return self.call(user or self.teacher, f'lesson/{self.lesson.id}/screen-access/', {'student_id': str((student or self.s1).id), **body})

    def act(self, user, access_id, action, **body):
        return self.call(user, f'screen-access/{access_id}/{action}/', body)

    def opened(self, user):
        return self.api(user).get(f'/api/v1/live/lesson/{self.lesson.id}/screen-access/').json()

    def sources(self, user):
        return set(next(p for p in self.fake.participants if p.identity == self.uid(user)).permission.can_publish_sources)

    def test_nothing_opens_until_the_student_agrees(self):
        resp = self.ask(control=True)
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        self.assertEqual((body['status'], body['control_requested'], body['control']), ('pending', True, False))
        self.assertEqual(self.fake.updates, [])
        # faqat shu ikki kishi xabar oladi
        self.assertEqual({u for u, _e in self.sent}, {self.teacher.id, self.s1.id})
        self.assertEqual(self.sent[0][1]['type'], 'screen_access')
        self.assertEqual([a['id'] for a in self.opened(self.s1)], [body['id']])
        self.assertEqual(self.opened(self.s2), [])

    def test_student_accepts_with_control_and_keeps_other_permissions(self):
        access = self.ask(control=True).json()
        body = self.act(self.s1, access['id'], 'accept', control=True).json()
        self.assertEqual((body['status'], body['control']), ('active', True))
        self.assertEqual(self.sources(self.s1), {TrackSource.MICROPHONE, TrackSource.SCREEN_SHARE, TrackSource.SCREEN_SHARE_AUDIO})

    def test_control_needs_its_own_explicit_consent(self):
        access = self.ask(control=True).json()
        self.assertIs(self.act(self.s1, access['id'], 'accept').json()['control'], False)
        view_only = self.ask(student=self.s2).json()  # so'ralmagan boshqarish ochilmaydi
        self.assertIs(self.act(self.s2, view_only['id'], 'accept', control=True).json()['control'], False)
        self.assertEqual(self.act(self.s1, access['id'], 'accept', control='yes').status_code, 400)

    def test_decline(self):
        access = self.ask().json()
        self.assertEqual(self.act(self.s1, access['id'], 'decline').json()['status'], 'declined')
        self.assertEqual(self.act(self.s1, access['id'], 'accept').status_code, 400)
        self.assertEqual(self.fake.updates, [])

    def test_either_side_stops_and_the_permission_is_taken_back(self):
        for user, reason in ((self.teacher, 'teacher'), (self.s1, 'student')):
            access = self.ask(control=True).json()
            self.act(self.s1, access['id'], 'accept', control=True)
            body = self.act(user, access['id'], 'stop').json()
            self.assertEqual((body['status'], body['reason'], body['control']), ('ended', reason, False))
            self.assertEqual(self.sources(self.s1), {TrackSource.MICROPHONE})

    def test_stopping_only_control_keeps_the_screen(self):
        access = self.ask(control=True).json()
        self.act(self.s1, access['id'], 'accept', control=True)
        body = self.act(self.s1, access['id'], 'stop', control_only=True).json()
        self.assertEqual((body['status'], body['control']), ('active', False))
        self.assertIn(TrackSource.SCREEN_SHARE, self.sources(self.s1))

    def test_viewing_can_be_upgraded_to_control(self):
        first = self.ask().json()
        self.act(self.s1, first['id'], 'accept')
        self.assertEqual(self.ask().status_code, 400)  # ekran allaqachon ochiq
        second = self.ask(control=True).json()
        self.assertEqual(len(self.opened(self.teacher)), 2)  # rozilik kutilguncha ko'rish uzilmaydi
        self.act(self.s1, second['id'], 'accept', control=True)
        self.assertEqual([a['id'] for a in self.opened(self.teacher)], [second['id']])
        self.assertIn(TrackSource.SCREEN_SHARE, self.sources(self.s1))

    def test_request_expires_and_a_new_one_replaces_the_old(self):
        old = self.ask().json()
        new = self.ask().json()
        self.assertEqual(self.act(self.s1, old['id'], 'accept').status_code, 400)
        ScreenAccess.objects.filter(pk=new['id']).update(created_at=timezone.now() - timedelta(seconds=61))
        self.assertEqual(self.act(self.s1, new['id'], 'accept').status_code, 400)
        self.assertEqual(self.opened(self.teacher), [])

    def test_who_may_ask_and_answer(self):
        self.assertEqual(self.ask(user=self.s2).status_code, 403)
        self.assertEqual(self.ask(user=make('mc_t9', User.Role.TEACHER)).status_code, 403)
        Lesson.objects.filter(pk=self.lesson.pk).update(host_delegate=self.s2)  # tashkilotchi o'quvchi ham so'ray olmaydi
        self.assertEqual(self.ask(user=self.s2).status_code, 403)
        access = self.ask().json()
        for action in ('accept', 'decline', 'stop'):
            self.assertEqual(self.act(self.s2, access['id'], action).status_code, 404)
        self.assertEqual(self.act(self.teacher, access['id'], 'accept').status_code, 404)  # o'qituvchi o'quvchi o'rniga rozi bo'lolmaydi

    def test_student_must_be_in_a_live_lesson(self):
        self.assertEqual(self.ask(student=self.s3).status_code, 400)
        self.assertEqual(self.ask(student=make('mc_x', User.Role.STUDENT)).status_code, 400)
        Lesson.objects.filter(pk=self.lesson.pk).update(status='scheduled')
        self.assertEqual(self.ask().status_code, 400)

    def test_livekit_failure_does_not_open_anything(self):
        access = self.ask().json()
        with mock.patch('apps.live.services.LiveKitAPI', mock.Mock(side_effect=RuntimeError('down'))):
            self.assertEqual(self.act(self.s1, access['id'], 'accept').status_code, 400)
        self.assertEqual(self.opened(self.s1)[0]['status'], 'pending')  # qayta urinish mumkin

    def active(self):
        access = self.ask(control=True).json()
        self.act(self.s1, access['id'], 'accept', control=True)
        return access['id']

    def reason(self, access_id):
        access = ScreenAccess.objects.get(pk=access_id)
        self.assertEqual((access.status, access.control), ('ended', False))
        return access.reason

    def test_closes_when_someone_leaves_or_rejoins_or_stops_sharing(self):
        access = self.active()
        self.call(self.s1, 'release-media/', {'lesson_id': str(self.lesson.id), 'kind': 'screen'})
        self.assertEqual(self.reason(access), 'student')
        access = self.active()
        self.claims(self.s1)
        self.assertEqual(self.reason(access), 'rejoined')
        access = self.active()
        self.call(self.teacher, 'leave/', {'lesson_id': str(self.lesson.id)})
        self.assertEqual(self.reason(access), 'left')

    def test_closes_with_the_lesson(self):
        access = self.active()
        lesson_services.finish_lesson(teacher=self.teacher, lesson=self.lesson)
        self.assertEqual(self.reason(access), 'lesson_ended')
        self.assertEqual(self.opened(self.teacher), [])
