"""Yangi qurilma xabari faqat HAQIQATAN yangi qurilmada; parol tiklangach majburiy almashtirish belgisi olinadi (2026-12-22)."""
from unittest.mock import patch

from django.core.cache import cache
from rest_framework.test import APITestCase

from apps.notifications.models import Notification

from . import services
from .models import ParentChildLink, User

PHONE = 'okhttp/4.12.0'
LAPTOP = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{} Safari/537.36'


class NewDeviceTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.student = User.objects.create_user(username='nd_s', password='Sinov-12345', role='student')
        self.parent = User.objects.create_user(username='nd_p', password='x', role='parent')
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status='approved')

    def login(self, agent, name=''):
        from django.test import RequestFactory

        request = RequestFactory().post('/', HTTP_USER_AGENT=agent, HTTP_X_DEVICE_NAME=name)
        return services.record_login(user=self.student, request=request)['new_device']

    def alerts(self):
        return Notification.objects.filter(kind='security.new_device').count()

    def test_switching_between_two_known_devices_does_not_alert_again(self):
        self.assertFalse(self.login(PHONE, 'Redmi Note 12'))  # birinchi kirish
        self.assertTrue(self.login(LAPTOP.format('140.0.0.0')))
        self.assertEqual([self.login(PHONE, 'Redmi Note 12'), self.login(LAPTOP.format('140.0.0.0'))], [False, False])
        self.assertEqual(self.alerts(), 1)

    def test_browser_update_is_not_a_new_device(self):
        self.login(LAPTOP.format('140.0.0.0'))
        self.assertFalse(self.login(LAPTOP.format('141.0.0.0')))

    def test_another_phone_with_the_same_app_is_a_new_device(self):
        self.login(PHONE, 'Redmi Note 12')
        self.assertTrue(self.login(PHONE, 'Samsung A54'))
        self.assertEqual(self.alerts(), 1)

    def test_password_reset_clears_the_forced_change_flag(self):
        User.objects.filter(pk=self.student.pk).update(email='nd@example.com', email_verified=True, must_change_password=True)
        with patch('apps.accounts.otp.check_email', return_value={}):
            token = services.password_reset_verify(code='1', email='nd@example.com')['reset_token']
        services.password_reset_confirm(reset_token=token, password='Yangi-Parol-77')
        self.student.refresh_from_db()
        self.assertFalse(self.student.must_change_password)
