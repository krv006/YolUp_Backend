"""Web push manzili foydalanuvchidan keladi: server u orqali ichki tarmoqqa so'rov yubormasligi kerak (SSRF)."""
from unittest import mock

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User

from . import services
from .models import Notification, PushSubscription

KEYS = {'p256dh': 'p', 'auth': 'a'}
INTERNAL = (
    'http://fcm.googleapis.com/fcm/send/x',  # HTTPS emas
    'https://127.0.0.1/x', 'https://10.0.0.5:6379/x', 'https://192.168.1.1/x', 'https://169.254.169.254/latest/meta-data',
    'https://[::1]/x', 'https://[fd00::1]/x', 'https://localhost/x', 'https://redis/x', 'https://db.internal/x',
    'https://printer.local/x', 'https://2130706433/x',
)


def resolving_to(address):
    return mock.patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', (address, 443))])


@override_settings(VAPID_PRIVATE_KEY='test-key', VAPID_PUBLIC_KEY='test-public')
class PushEndpointSafetyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='push_s', password='x', role='student')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def subscribe(self, endpoint):
        return self.api.post('/api/v1/notifications/push/subscribe/', {'endpoint': endpoint, 'keys': KEYS}, format='json')

    def send(self):
        note = Notification.objects.create(sender=self.user, description='x', target_type='user')
        with mock.patch('pywebpush.webpush') as webpush:
            services.send_web_push(note, [self.user])
        return webpush

    def test_internal_addresses_cannot_be_subscribed(self):
        for endpoint in INTERNAL:
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.subscribe(endpoint).status_code, 400)
        self.assertFalse(PushSubscription.objects.exists())

    def test_real_push_services_can_be_subscribed(self):
        for endpoint in (
            'https://fcm.googleapis.com/fcm/send/abc', 'https://updates.push.services.mozilla.com/wpush/v2/abc',
            'https://web.push.apple.com/abc', 'https://wns2-pn1p.notify.windows.com/w/?token=abc',
        ):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.subscribe(endpoint).status_code, 201)

    def test_stored_internal_endpoint_is_never_called(self):
        PushSubscription.objects.create(user=self.user, endpoint='https://169.254.169.254/latest', p256dh='p', auth='a')
        self.assertFalse(self.send().called)
        self.assertFalse(PushSubscription.objects.exists())  # yaroqsiz qator tozalanadi

    def test_name_that_resolves_to_an_internal_address_is_never_called(self):
        PushSubscription.objects.create(user=self.user, endpoint='https://push.attacker.example/x', p256dh='p', auth='a')
        with resolving_to('10.1.2.3'):
            self.assertFalse(self.send().called)

    def test_redirects_are_not_followed(self):
        PushSubscription.objects.create(user=self.user, endpoint='https://fcm.googleapis.com/fcm/send/x', p256dh='p', auth='a')
        with resolving_to('142.250.0.1'):
            session = self.send().call_args.kwargs['requests_session']
        with mock.patch('requests.Session.request', autospec=True) as sent:
            session.post('https://fcm.googleapis.com/fcm/send/x', data=b'')
        self.assertIs(sent.call_args.kwargs['allow_redirects'], False)
