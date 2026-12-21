"""Backend auditi (2026-12-22): tasdiqlangan email bitta akkauntniki, bog'lanish so'rovi bezovta qilmaydi, turlar to'liq."""
import re
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient, APITestCase

from apps.notifications.models import NotificationRecipient
from apps.notifications.serializers import KIND_TITLES

from . import services
from .models import User


def make(username, role=User.Role.STUDENT, **extra):
    return User.objects.create_user(username, password='x', role=role, **extra)


class VerifyEmailTests(APITestCase):
    def verify(self, user):
        with patch('apps.accounts.otp.check_email', return_value={'user': str(user.id), 'email': user.email}):
            return services.verify_email(user=user, code='1')

    def test_an_address_verified_by_someone_else_cannot_be_verified_again(self):
        make('a', email='x@example.com', email_verified=True)
        late = make('b', email='x@example.com')
        with self.assertRaises(ValidationError):
            self.verify(late)
        late.refresh_from_db()
        self.assertFalse(late.email_verified)

    def test_the_real_owner_frees_the_address_from_unverified_accounts(self):
        squatter, owner = make('a', email='x@example.com'), make('b', email='x@example.com')
        self.verify(owner)
        squatter.refresh_from_db()
        self.assertEqual(squatter.email, '')


class LinkRequestSpamTests(APITestCase):
    def setUp(self):
        self.parent, self.student = make('p', User.Role.PARENT), make('s')

    def post(self, path, **body):
        client = APIClient()
        client.force_authenticate(self.parent)
        return client.post(f'/api/v1/auth/links/{path}', body, format='json')

    def test_requesting_and_cancelling_in_a_loop_notifies_once(self):
        for _attempt in range(3):
            link, created = services.request_link(parent=self.parent, username='s')
            self.assertTrue(created)
            services.cancel_link(parent=self.parent, link_id=link.id)
        self.assertEqual(NotificationRecipient.objects.filter(user=self.student, notification__kind='link.request').count(), 1)

    def test_a_reminder_is_not_a_way_around_the_limit(self):
        from rest_framework.exceptions import Throttled
        for _attempt in range(2):
            link, _created = services.request_link(parent=self.parent, username='s')
            if _attempt == 0:
                services.cancel_link(parent=self.parent, link_id=link.id)
        with self.assertRaises(Throttled):
            services.remind_link(parent=self.parent, link_id=link.id)


class NotificationKindTests(APITestCase):
    def test_every_kind_sent_by_the_code_has_its_own_title(self):
        """`KIND_TITLES` da yo'q turda ro'yxat kartasi noto'g'ri sarlavha ("E'lon") ko'rsatadi."""
        used = set()
        for path in Path(settings.BASE_DIR, 'apps').rglob('*.py'):
            if path.name.startswith('test') or 'migrations' in path.parts:
                continue
            for call in re.finditer(r"(?:send_notification|send_event)\((.*?)\n\s*\)", path.read_text(encoding='utf-8'), re.S):
                used |= {k for k in re.findall(r"kind=[^,\n]*", call.group(1)) for k in re.findall(r"'([a-z_.]+)'", k)}
        self.assertGreater(len(used), 20)
        self.assertEqual(sorted(used - set(KIND_TITLES)), [])


class FailedCodeTests(APITestCase):
    def test_a_code_that_was_not_sent_does_not_use_up_the_daily_limit(self):
        from django.core.cache import cache

        from . import otp

        cache.clear()
        self.addCleanup(cache.clear)
        with patch('apps.accounts.otp.sms.send_sms', side_effect=ValidationError('x')):
            for _i in range(otp.DAILY_LIMIT + 1):
                with self.assertRaises(ValidationError):
                    otp.issue(scope='audit', phone='+998901112233')
        with patch('apps.accounts.otp.sms.send_sms'):
            self.assertTrue(otp.issue(scope='audit', phone='+998901112233')['sent'])
