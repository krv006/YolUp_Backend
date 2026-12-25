"""Bildirishnoma matni va sarlavhasi QABUL QILUVCHINING tilida chiqadi, yuboruvchining tilida emas."""
from unittest import mock

from django.utils import translation
from django.utils.translation import gettext as _
from rest_framework.test import APITestCase

from apps.accounts.models import User

from . import services
from .models import Notification
from .serializers import NotificationSerializer


def _text():
    return _('Dars yozuvi tayyor: %(title)s') % {'title': 'Algebra'}


class RecipientLanguageTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='lang_t', password='x', role=User.Role.TEACHER)
        self.uz = User.objects.create_user(username='lang_uz', password='x', role=User.Role.STUDENT)
        self.ru = User.objects.create_user(username='lang_ru', password='x', role=User.Role.STUDENT, preferred_language='ru')

    def send(self):
        with translation.override('en'):  # yuboruvchining tili natijaga ta'sir qilmasligi kerak
            return services.send_event(
                sender=self.teacher, recipients=[self.uz, self.ru], description=_text, kind='recording_ready',
            )

    def inbox(self, user, lang):
        self.client.force_authenticate(user)
        response = self.client.get('/api/v1/notifications/', HTTP_ACCEPT_LANGUAGE=lang)
        rows = response.data['results'] if isinstance(response.data, dict) else response.data
        return rows[0]['notification']

    def test_inbox_shows_each_language(self):
        self.send()
        self.assertEqual(self.inbox(self.uz, 'uz')['body'], 'Dars yozuvi tayyor: Algebra')
        row = self.inbox(self.ru, 'ru')
        self.assertIn('Algebra', row['body'])
        self.assertNotIn('Dars yozuvi', row['body'])
        self.assertNotIn('Dars yozuvi', row['description'])
        self.assertNotEqual(row['title'], 'Dars yozuvi tayyor')
        self.assertNotIn('i18n', row['data'])

    def test_stored_text_is_uzbek(self):
        self.send()
        self.assertEqual(Notification.objects.get().description, 'Dars yozuvi tayyor: Algebra')

    def test_push_uses_recipient_language(self):
        notification = self.send()
        for user in (self.uz, self.ru):
            services.register_push_device(user=user, token=f'tok-{user.username}', platform='android', device_id=user.username)
        messaging = mock.MagicMock()
        messaging.Notification.side_effect = lambda **kw: kw
        messaging.Message.side_effect = lambda **kw: kw
        for name in ('UnregisteredError', 'SenderIdMismatchError'):
            setattr(messaging, name, type(name, (Exception,), {}))
        with mock.patch.object(services, '_firebase_messaging', return_value=messaging):
            services.send_mobile_push(notification, [self.uz, self.ru])
        sent = {c.args[0]['token']: c.args[0]['notification'] for c in messaging.send.call_args_list}
        self.assertEqual(sent['tok-lang_uz']['body'], 'Dars yozuvi tayyor: Algebra')
        self.assertNotIn('Dars yozuvi', sent['tok-lang_ru']['body'])
        self.assertNotEqual(sent['tok-lang_ru']['title'], sent['tok-lang_uz']['title'])

    def test_websocket_payload_is_per_language(self):
        seen = {}

        async def fake_send(layer, user_ids, payload):
            for user_id in user_ids:
                seen[user_id] = payload

        with mock.patch('apps.notifications.realtime._send_all', fake_send), \
                mock.patch('channels.layers.get_channel_layer', return_value=object()), \
                self.captureOnCommitCallbacks(execute=True):
            self.send()
        self.assertEqual(seen[self.uz.id]['body'], 'Dars yozuvi tayyor: Algebra')
        self.assertNotIn('Dars yozuvi', seen[self.ru.id]['body'])

    def test_support_reply_title_is_in_recipient_language(self):
        from apps.support.models import SupportTicket

        admin = User.objects.create_superuser(username='lang_a', password='x', email='a@example.com')
        ticket = SupportTicket.objects.create(user=self.ru, subject='Savol', number=1)
        self.client.force_authenticate(admin)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(f'/api/v1/support/tickets/{ticket.id}/reply/', {'message': 'Javob'}, HTTP_ACCEPT_LANGUAGE='uz')
        self.assertLess(response.status_code, 300, response.data)
        self.assertNotIn('Murojaat', self.inbox(self.ru, 'ru')['title'])

    def test_plain_text_is_left_as_written(self):
        services.send_event(sender=self.teacher, recipients=[self.ru], description="Ertaga dars yo'q", kind='')
        self.assertEqual(self.inbox(self.ru, 'ru')['body'], "Ertaga dars yo'q")

    def test_serializer_follows_the_active_language(self):
        notification = self.send()
        with translation.override('uz'):
            data = NotificationSerializer(notification).data
        self.assertEqual(data['title'], 'Dars yozuvi tayyor')
