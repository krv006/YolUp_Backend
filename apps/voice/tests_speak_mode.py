"""Ovozli xonada gapirish tartibi: hamma gapiradi yoki faqat qo'l ko'tarib ruxsat olgan (Telegram jonli efiri kabi)."""
from unittest.mock import patch

import jwt as pyjwt
from livekit.protocol.models import TrackSource

from apps.accounts.models import User

from .models import VoiceRoom
from .tests import VoiceRoomTestBase


class SpeakModeBase(VoiceRoomTestBase):
    def setUp(self):
        super().setUp()
        self.student = User.objects.get(username='v_student')
        self.student2 = User.objects.get(username='v_student2')
        patcher = patch('apps.voice.services._livekit')
        self.livekit = patcher.start()
        self.addCleanup(patcher.stop)

    def room(self, **extra):
        response = self.create_room(self.teacher_token, **extra)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def post(self, token, room, path='', data=None, method='post'):
        self.auth(token)
        with self.captureOnCommitCallbacks(execute=True):
            return getattr(self.client, method)(f"/api/v1/voice-rooms/{room['id']}/{path}", data or {}, format='json')

    def join(self, token, room):
        response = self.post(token, room, 'join/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def grants(self, payload):
        return pyjwt.decode(payload['token'], options={'verify_signature': False})['video']

    def changes(self):
        """LiveKit'ga yuborilgan ruxsat o'zgarishlari: {identity: gapira oladimi}."""
        found = {}
        for call in self.livekit.call_args_list:
            _what, method, message = call.args
            if method == 'update_participant':
                permission = message.permission
                found[message.identity] = permission.can_publish
                self.assertTrue(permission.can_subscribe)
                if permission.can_publish:
                    self.assertEqual(list(permission.can_publish_sources), [TrackSource.MICROPHONE])
        return found


class SpeakModeTokenTests(SpeakModeBase):
    def test_default_mode_lets_everyone_speak(self):
        room = self.room()
        self.assertEqual(room['speak_mode'], 'open')
        payload = self.join(self.student_token, room)
        self.assertTrue(self.grants(payload)['canPublish'])
        self.assertTrue(payload['can_speak'])

    def test_raise_hand_mode_joins_students_as_listeners(self):
        room = self.room(speak_mode='raise_hand')
        self.assertEqual(room['speak_mode'], 'raise_hand')
        payload = self.join(self.student_token, room)
        self.assertFalse(self.grants(payload)['canPublish'])
        self.assertTrue(self.grants(payload)['canSubscribe'])
        self.assertFalse(payload['can_speak'])
        self.assertEqual(payload['speak_mode'], 'raise_hand')
        self.assertTrue(self.grants(self.join(self.teacher_token, room))['canPublish'])

    def test_allowed_student_gets_a_speaking_token(self):
        room = self.room(speak_mode='raise_hand')
        self.join(self.student_token, room)
        self.post(self.student_token, room, 'raise-hand/')
        self.post(self.teacher_token, room, f'raise-hand/{self.student.id}/allow/')
        self.assertTrue(self.join(self.student_token, room)['can_speak'])

    def test_unknown_mode_is_400(self):
        for value in ('loud', 5, None, ['open']):
            response = self.create_room(self.teacher_token, speak_mode=value)
            self.assertEqual(response.status_code, 400, f'{value!r}: {response.content}')


class SpeakModeHandTests(SpeakModeBase):
    def setUp(self):
        super().setUp()
        self.r = self.room(speak_mode='raise_hand')
        self.join(self.student_token, self.r)
        self.post(self.student_token, self.r, 'raise-hand/')
        self.identity = f'user-{self.student.id}'

    def test_allow_opens_the_microphone(self):
        self.post(self.teacher_token, self.r, f'raise-hand/{self.student.id}/allow/')
        self.assertEqual(self.changes(), {self.identity: True})

    def test_dismiss_closes_the_microphone(self):
        self.post(self.teacher_token, self.r, f'raise-hand/{self.student.id}/allow/')
        self.post(self.teacher_token, self.r, f'raise-hand/{self.student.id}/dismiss/')
        self.assertEqual(self.changes(), {self.identity: False})

    def test_lowering_own_hand_closes_the_microphone(self):
        self.post(self.teacher_token, self.r, f'raise-hand/{self.student.id}/allow/')
        self.post(self.student_token, self.r, 'raise-hand/', method='delete')
        self.assertEqual(self.changes(), {self.identity: False})

    def test_pressing_raise_again_keeps_the_permission(self):
        self.post(self.teacher_token, self.r, f'raise-hand/{self.student.id}/allow/')
        self.assertEqual(self.post(self.student_token, self.r, 'raise-hand/').json()['status'], 'allowed')


class SpeakModeSwitchTests(SpeakModeBase):
    def setUp(self):
        super().setUp()
        self.r = self.room()
        for token in (self.teacher_token, self.student_token, self.other_student_token):
            self.join(token, self.r)
        self.students = {f'user-{self.student.id}', f'user-{self.student2.id}'}

    def switch(self, token, mode):
        return self.post(token, self.r, 'speak-mode/', {'speak_mode': mode})

    def test_switch_to_raise_hand_mutes_students_only(self):
        response = self.switch(self.teacher_token, 'raise_hand')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['speak_mode'], 'raise_hand')
        self.assertEqual(self.changes(), dict.fromkeys(self.students, False))

    def test_switch_back_opens_everyone(self):
        self.switch(self.teacher_token, 'raise_hand')
        self.livekit.reset_mock()
        self.switch(self.teacher_token, 'open')
        self.assertEqual(self.changes(), dict.fromkeys(self.students, True))

    def test_same_mode_again_changes_nothing(self):
        self.assertEqual(self.switch(self.teacher_token, 'open').status_code, 200)
        self.assertEqual(self.changes(), {})

    def test_only_the_owner_switches(self):
        self.assertEqual(self.switch(self.student_token, 'raise_hand').status_code, 403)
        self.assertEqual(self.switch(self.outsider_token, 'raise_hand').status_code, 403)
        self.assertEqual(VoiceRoom.objects.get(pk=self.r['id']).speak_mode, 'open')

    def test_bad_value_and_closed_room_are_400(self):
        for value in ('loud', 5, None, ['open'], {}):
            self.assertEqual(self.switch(self.teacher_token, value).status_code, 400, repr(value))
        self.post(self.teacher_token, self.r, 'close/')
        self.assertEqual(self.switch(self.teacher_token, 'raise_hand').status_code, 400)
