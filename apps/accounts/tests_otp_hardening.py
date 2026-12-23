"""OTP urinishlari chegarasi va WebSocket'da bloklangan akkaunt."""
from unittest import mock

from asgiref.sync import async_to_sync
from django.core.cache import cache
from django.test import TestCase, TransactionTestCase
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts import otp
from apps.accounts.models import User

PHONE = '+998901234567'


class OtpAttemptsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        with mock.patch('apps.accounts.otp.sms.send_sms'), mock.patch('apps.accounts.otp.secrets.randbelow', return_value=12345):
            otp.issue(scope='t', phone=PHONE, payload={'ok': 1})

    def test_correct_code_works_once(self):
        self.assertEqual(otp.check(scope='t', phone=PHONE, code='12345'), {'ok': 1})
        with self.assertRaises(ValidationError):
            otp.check(scope='t', phone=PHONE, code='12345')

    def test_code_is_burned_after_max_wrong_attempts(self):
        for _ in range(otp.MAX_ATTEMPTS):
            with self.assertRaises(ValidationError):
                otp.check(scope='t', phone=PHONE, code='00000')
        with self.assertRaises(ValidationError):
            otp.check(scope='t', phone=PHONE, code='12345')

    def test_stale_entry_read_by_parallel_requests_still_counts(self):
        """Parallel so'rovlar kodni oldin o'qib olgan bo'lsa ham, umumiy hisoblagich chegarani ushlab turadi."""
        key = f'otp:code:t:{otp.sms.normalize_phone(PHONE)}'
        entry = cache.get(key)
        with mock.patch('apps.accounts.otp.cache.get', return_value=entry):
            for _ in range(otp.MAX_ATTEMPTS):
                with self.assertRaises(ValidationError):
                    otp.check(scope='t', phone=PHONE, code='00000')
            with self.assertRaises(ValidationError):
                otp.check(scope='t', phone=PHONE, code='12345')

    def test_new_code_resets_attempts(self):
        for _ in range(otp.MAX_ATTEMPTS - 1):
            with self.assertRaises(ValidationError):
                otp.check(scope='t', phone=PHONE, code='00000')
        cache.delete(f'otp:cool:t:{otp.sms.normalize_phone(PHONE)}')
        with mock.patch('apps.accounts.otp.sms.send_sms'), mock.patch('apps.accounts.otp.secrets.randbelow', return_value=54321):
            otp.issue(scope='t', phone=PHONE)
        with self.assertRaises(ValidationError):
            otp.check(scope='t', phone=PHONE, code='00000')
        self.assertEqual(otp.check(scope='t', phone=PHONE, code='54321'), {})


class WebSocketInactiveUserTests(TransactionTestCase):
    # TransactionTestCase: `database_sync_to_async` har chaqiruvda `close_old_connections()` qiladi; `TestCase` tranzaksiyasi
    # ichida (autocommit o'chiq) Django ulanishni yopib yuboradi va Postgres'da test yiqiladi (sqlite'da ko'rinmaydi)
    def test_deactivated_user_cannot_connect(self):
        from apps.chat.ws_auth import _user_from_token

        user = User.objects.create_user(username='ws_blocked', password='x' * 12)
        token = str(AccessToken.for_user(user))
        self.assertTrue(async_to_sync(_user_from_token)(token).is_authenticated)
        User.objects.filter(pk=user.pk).update(is_active=False)
        self.assertFalse(async_to_sync(_user_from_token)(token).is_authenticated)
