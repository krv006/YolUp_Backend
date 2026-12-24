"""Chat xabari bildirishnomasi Telegramdagidek (2026-12-24): shu chatni ochib turmagan a'zoga telefonga boradi,
ilova boshqa sahifada ochiq bo'lsa ham. Brauzer push'i esa avvalgidek faqat oflayn a'zoga."""
import asyncio
from unittest import mock

from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.cache import cache
from django.test import TransactionTestCase
from firebase_admin import messaging
from firebase_admin._messaging_encoder import MessageEncoder
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from apps.chat import presence, push
from apps.chat import services as chat_services
from apps.chat.models import Message
from apps.chat.tests_v2 import ChatV2Base
from apps.homework.models import Assignment
from apps.lessons.models import Course, Enrollment
from apps.notifications import services
from apps.notifications.models import Notification


class ChatPushRuleTests(ChatV2Base):
    def setUp(self):
        super().setUp()
        cache.clear()

    def send_push(self, message):
        with mock.patch('apps.notifications.services.send_web_push') as web, \
                mock.patch('apps.notifications.services.send_mobile_push') as mobile:
            push._send(message.id)
        return (
            {u.username for u in mobile.call_args.args[1]} if mobile.called else set(),
            {u.username for u in web.call_args.args[1]} if web.called else set(),
        )

    def message(self):
        return Message.objects.create(room=self.room, sender=self.teacher, text='Salom')

    def test_app_open_on_another_screen_still_gets_the_phone_push(self):
        presence.mark_online(self.student.id)  # bildirishnoma ulanishi: ilova ochiq, lekin bu chatda emas
        mobile, web = self.send_push(self.message())
        self.assertEqual(mobile, {'s1', 's3'})
        self.assertEqual(web, {'s3'})

    def test_the_member_looking_at_this_chat_gets_nothing(self):
        presence.mark_online(self.student.id, presence.room_connection(self.room.id, 'ws1'))
        mobile, web = self.send_push(self.message())
        self.assertEqual(mobile, {'s3'})
        self.assertEqual(web, {'s3'})

    def test_a_member_skipped_for_watching_the_chat_is_logged(self):
        """2026-12-24: "push kelmadi" shikoyatini logdan hal qilib bo'lsin."""
        presence.mark_online(self.student.id, presence.room_connection(self.room.id, 'ws1'))
        with self.assertLogs('apps', 'INFO') as logs:
            self.send_push(self.message())
        self.assertIn(f'chatni ochib turibdi={self.student.id}', '\n'.join(logs.output))

    def test_looking_at_another_chat_does_not_mute_this_one(self):
        presence.mark_online(self.student.id, presence.room_connection('boshqa-xona', 'ws1'))
        mobile, _web = self.send_push(self.message())
        self.assertEqual(mobile, {'s1', 's3'})

    def test_the_next_message_is_not_swallowed_for_half_a_minute(self):
        with mock.patch('django.core.cache.backends.locmem.time.time', return_value=1_000_000.0):
            self.send_push(self.message())
        with mock.patch('django.core.cache.backends.locmem.time.time', return_value=1_000_005.0):
            mobile, web = self.send_push(self.message())
        self.assertEqual(mobile, {'s1', 's3'})
        self.assertEqual(web, set())  # brauzer: avvalgidek 30 soniyada bitta

    def test_a_homework_card_sent_by_hand_is_pushed(self):
        assignment = Assignment.objects.create(course=self.course, title='1-vazifa', status=Assignment.Status.ACTIVE)
        with mock.patch('apps.chat.push.schedule') as scheduled, self.captureOnCommitCallbacks(execute=True):
            chat_services.post_homework_message(user=self.teacher, room_id=self.room.id, assignment_id=assignment.id)
        self.assertEqual(scheduled.call_count, 1)


class ViewingSocketTests(TransactionTestCase):
    """Chat WebSocket'i "shu chatni ko'rib turibdi" belgisini o'zi qo'yadi va "away"/yopilishda oladi."""

    def setUp(self):
        cache.clear()
        self.teacher = User.objects.create_user('pv_t', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('pv_s', password='x', role=User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='K')
        self.room = chat_services.ensure_course_room(self.course)
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)

    def viewers(self):
        return presence.viewing_ids([self.student.id], self.room.id)

    async def settle(self, expected):
        for _attempt in range(100):
            if await database_sync_to_async(self.viewers)() == expected:
                return
            await asyncio.sleep(0.02)
        self.assertEqual(await database_sync_to_async(self.viewers)(), expected)

    async def test_the_chat_socket_marks_the_viewer_until_away_or_closed(self):
        from root.asgi import application

        me = {str(self.student.id)}
        comm = WebsocketCommunicator(application, f'/ws/chat/{self.room.id}/?token={AccessToken.for_user(self.student)}')
        connected, _code = await comm.connect(timeout=3)
        self.assertTrue(connected)
        await self.settle(me)
        await comm.send_json_to({'type': 'presence', 'state': 'away'})
        await self.settle(set())
        await comm.send_json_to({'type': 'presence', 'state': 'active'})
        await self.settle(me)
        await comm.disconnect()
        await self.settle(set())


class FcmMessageTests(ChatV2Base):
    """FCM ga ketadigan xabarning o'zi: bir suhbatniki bitta `tag` ostida (telefonda yangilanadi, to'planmaydi)."""

    def test_every_phone_send_is_logged_without_the_token(self):
        services.register_push_device(user=self.student, token='sirli-token', platform='android', device_id='d1')
        note = Notification(description='Maxfiy matn', kind='chat_message', link_type='chat_room', link_id=str(self.room.id))
        with mock.patch('apps.notifications.services._firebase_messaging', return_value=messaging), \
                mock.patch.object(messaging, 'send'), self.assertLogs('apps', 'INFO') as logs:
            services.send_mobile_push(note, [self.student], title='Algebra')
        line = '\n'.join(logs.output)
        self.assertIn(f'mobile push yuborildi: user={self.student.id}', line)
        self.assertIn('kind=chat_message', line)
        self.assertNotIn('sirli-token', line)
        self.assertNotIn('Maxfiy', line)

    def sent(self, **kwargs):
        services.register_push_device(user=self.student, token='tok', platform='android', device_id='d1')
        note = Notification(description='Salom', kind='chat_message', link_type='chat_room', link_id=str(self.room.id))
        with mock.patch('apps.notifications.services._firebase_messaging', return_value=messaging), \
                mock.patch.object(messaging, 'send') as send:
            services.send_mobile_push(note, [self.student], title='Algebra', **kwargs)
        return MessageEncoder().default(send.call_args.args[0])

    def test_a_chat_push_is_grouped_by_conversation(self):
        data = self.sent(tag='chat:abc')
        self.assertEqual(data['android']['notification']['tag'], 'chat:abc')
        self.assertEqual(data['apns']['payload']['aps']['thread-id'], 'chat:abc')

    def test_other_notifications_stay_separate(self):
        data = self.sent()
        self.assertNotIn('notification', data['android'])
        self.assertNotIn('thread-id', data['apns']['payload']['aps'])
