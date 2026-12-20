"""Kuzatuvchi (2026-12-20): farzandi va uning o'qituvchisi bilan chat, real vaqtdagi oxirgi faollik, necha marta chiqqanda xabar."""
from unittest import mock

from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Consent, ParentChildLink, User
from apps.lessons.models import Course, Enrollment, FocusAlert, Lesson
from apps.notifications.models import NotificationRecipient

from . import presence
from .models import ChatRoom
from .tests_list_realtime import make


class ParentBase(APITestCase):
    def setUp(self):
        cache.clear()
        self.teacher, self.child = make('fc_t', User.Role.TEACHER), make('fc_s', User.Role.STUDENT)
        self.parent, self.stranger = make('fc_p', User.Role.PARENT), make('fc_x', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Ingliz')
        Enrollment.objects.create(course=self.course, student=self.child, status=Enrollment.Status.APPROVED)
        self.link = ParentChildLink.objects.create(parent=self.parent, student=self.child, status='approved')

    def api(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def post(self, user, url, body):
        with self.captureOnCommitCallbacks(execute=True):
            return self.api(user).post(url, body, format='json')

    def open(self, user, other):
        return self.post(user, '/api/v1/chat/rooms/direct/open/', {'user_id': str(other.id)})

    def write(self, user, room_id):
        return self.post(user, f'/api/v1/chat/rooms/{room_id}/send/', {'text': 'salom'}).status_code


class FamilyChatTests(ParentBase):
    def test_parent_and_child_share_one_open_room(self):
        body = self.open(self.parent, self.child).json()
        self.assertEqual((body['direct_status'], body['other_user']['id']), ('active', str(self.child.id)))
        again = self.open(self.child, self.parent).json()
        self.assertEqual((again['id'], again['other_user']['id']), (body['id'], str(self.parent.id)))
        self.assertEqual((self.write(self.parent, body['id']), self.write(self.child, body['id'])), (201, 201))
        for user in (self.parent, self.child):
            self.assertIn(body['id'], str(self.api(user).get('/api/v1/chat/rooms/').json()))

    def test_room_closes_with_the_link(self):
        room = self.open(self.parent, self.child).json()['id']
        self.link.status = 'declined'
        self.link.save()
        self.assertEqual((self.write(self.parent, room), self.write(self.child, room)), (403, 403))
        self.assertEqual(self.open(self.parent, self.child).status_code, 403)

    def test_strangers_stay_closed(self):
        for one, other in ((self.parent, self.stranger), (self.stranger, self.parent), (self.child, self.stranger)):
            self.assertEqual(self.open(one, other).status_code, 403)
        pending = make('fc_p2', User.Role.PARENT)
        ParentChildLink.objects.create(parent=pending, student=self.child)
        self.assertEqual(self.open(pending, self.child).status_code, 403)
        self.assertEqual(self.open(self.stranger, self.teacher).status_code, 403)  # o'quvchi o'qituvchiga so'rov yuboradi

    def test_nobody_blocks_the_family_room(self):
        room = self.open(self.parent, self.child).json()['id']
        for user in (self.parent, self.child):
            resp = self.post(user, '/api/v1/chat/rooms/direct/respond/', {'room_id': room, 'action': 'block'})
            self.assertEqual(resp.status_code, 403)

    def test_parent_opens_the_childs_teacher(self):
        ChatRoom.objects.filter(student=self.parent).delete()
        body = self.open(self.parent, self.teacher).json()
        self.assertEqual((body['direct_status'], body['other_user']['id']), ('active', str(self.teacher.id)))
        self.assertEqual(self.write(self.parent, body['id']), 201)
        ChatRoom.objects.filter(pk=body['id']).update(direct_status='blocked', blocked_by=self.teacher)
        self.assertEqual(self.open(self.parent, self.teacher).status_code, 403)  # o'qituvchining qarorini ocha olmaydi
        self.assertEqual(self.open(self.parent, make('fc_t2', User.Role.TEACHER)).status_code, 403)

    def test_search_says_write_and_teachers_by_child(self):
        rows = self.api(self.parent).get('/api/v1/auth/users/search/?q=fc_').json()
        can = {r['username']: r['can_message'] for r in rows}
        self.assertEqual((can['fc_s'], can['fc_t'], can['fc_x']), ('write', 'write', 'none'))
        url = '/api/v1/chat/rooms/teachers/?child='
        self.assertEqual([t['username'] for t in self.api(self.parent).get(f'{url}{self.child.id}').json()], ['fc_t'])
        self.assertEqual(self.api(self.parent).get(f'{url}{self.stranger.id}').json(), [])
        self.assertEqual(self.api(self.parent).get(f'{url}x').status_code, 400)


class ParentActivityTests(ParentBase):
    """Kuzatuvchi ilovasi WebSocket ochmasa ham suhbatdosh ekranidagi vaqt yangilanadi."""

    def events(self, func):
        sent = []

        class Layer:
            async def group_send(self, group, message):
                sent.append((group, message['event']))

        with mock.patch('channels.layers.get_channel_layer', return_value=Layer()):
            func()
        return sent

    def test_http_activity_reaches_the_open_chat(self):
        sent = self.events(lambda: presence.touch_from_request(self.parent.id))
        room = ChatRoom.objects.get(student=self.parent, teacher=self.teacher)
        groups = {g for g, _e in sent}
        self.assertTrue(any(str(self.teacher.id) in g for g in groups))
        self.assertTrue(any(str(room.id) in g for g in groups))
        event = sent[0][1]
        self.assertEqual((event['type'], event['user_id'], event['is_online']), ('presence', str(self.parent.id), False))
        self.parent.refresh_from_db()
        self.assertGreater(self.parent.last_seen_at, timezone.now() - timezone.timedelta(minutes=1))
        self.assertEqual(self.events(lambda: presence.touch_from_request(self.parent.id)), [])  # har so'rovda emas

    def test_open_socket_is_not_reported_as_offline(self):
        presence.mark_online(self.parent.id, 'a')
        self.assertEqual(self.events(lambda: presence.touch_from_request(self.parent.id)), [])

    def test_parent_follows_the_child_without_a_chat(self):
        sent = self.events(lambda: presence.broadcast_presence(self.child.id, True))
        self.assertTrue(any(str(self.parent.id) in g for g, _e in sent))

    def test_link_list_uses_the_same_online_rule(self):
        row = lambda: self.api(self.parent).get('/api/v1/auth/links/').json()  # noqa: E731
        online = lambda: (row()['results'] if isinstance(row(), dict) else row())[0]['is_online']  # noqa: E731
        User.objects.filter(pk=self.child.pk).update(last_seen_at=timezone.now())
        self.assertIs(online(), False)
        presence.mark_online(self.child.id, 'a')
        self.assertIs(online(), True)


class FocusThresholdTests(ParentBase):
    def setUp(self):
        super().setUp()
        self.lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), duration_min=45, status='live')
        self.url = f'/api/v1/auth/links/{self.link.id}/'

    def exit(self, times=1):
        for _i in range(times):
            body = self.post(self.child, '/api/v1/live/focus/', {'lesson_id': str(self.lesson.id), 'kind': 'exit'}).json()
        return body

    def alerts(self, user):
        return list(NotificationRecipient.objects.filter(user=user, notification__kind='focus.alert').select_related('notification'))

    def set(self, value, user=None):
        return self.api(user or self.parent).patch(self.url, {'focus_alert_after': value}, format='json')

    def test_three_by_default_and_only_once(self):
        self.exit(2)
        self.assertEqual(self.alerts(self.parent), [])
        self.assertTrue(self.exit()['parent_notified'])
        (row,) = self.alerts(self.parent)
        self.assertEqual((row.notification.data['exit_count'], row.notification.link_id), (3, str(self.lesson.id)))
        self.assertIn('3 marta', row.notification.description)
        self.exit(4)
        self.assertEqual(len(self.alerts(self.parent)), 1)

    def test_each_parent_has_an_own_threshold(self):
        other = make('fc_p3', User.Role.PARENT)
        ParentChildLink.objects.create(parent=other, student=self.child, status='approved')
        self.assertEqual(self.set(5).json()['focus_alert_after'], 5)
        self.assertEqual(self.exit(3)['threshold'], 3)
        self.assertEqual((len(self.alerts(self.parent)), len(self.alerts(other))), (0, 1))
        self.exit(2)
        self.assertEqual((len(self.alerts(self.parent)), len(self.alerts(other))), (1, 1))

    def test_first_exit_when_set_to_one(self):
        self.set(1)
        self.assertTrue(self.exit()['parent_notified'])
        self.assertEqual(len(self.alerts(self.parent)), 1)

    def test_bad_values_and_foreign_links(self):
        for bad in (0, 21, -1, 'x', '', None, True, 2.5):
            self.assertEqual(self.set(bad).status_code, 400, bad)
        self.assertEqual(self.set(4, make('fc_p4', User.Role.PARENT)).status_code, 404)
        self.assertEqual(self.set(4, self.child).status_code, 403)

    def test_consent_and_muting_are_respected(self):
        self.parent.muted_kinds = ['focus.alert']
        self.parent.save()
        self.exit(3)
        self.assertEqual(self.alerts(self.parent), [])
        FocusAlert.objects.all().delete()
        self.parent.muted_kinds = []
        self.parent.save()
        Consent.objects.create(student=self.child, granted_by=self.parent, kind='analytics', granted=False)
        self.exit()
        self.assertEqual(self.alerts(self.parent), [])

    def test_student_does_not_see_the_setting(self):
        body = self.api(self.child).get('/api/v1/auth/links/').json()
        self.assertIsNone((body['results'] if isinstance(body, dict) else body)[0]['focus_alert_after'])
