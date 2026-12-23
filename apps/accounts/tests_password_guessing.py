"""Akkaunt bog'lashda begona akkaunt parolini taxmin qilib bo'lmasin: urinishlar faqat so'rov egasi bo'yicha emas,
nishondagi akkaunt bo'yicha ham sanaladi (ko'p akkaunt ochib chegarani aylanib o'tib bo'lmaydi)."""
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from .models import User

PASSWORD = 'Victim-Parol-2026'


class LinkPasswordGuessingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        User.objects.create_user(username='link_victim', password=PASSWORD, role='teacher')

    def guess(self, attacker: int, password: str, username: str = 'link_victim') -> int:
        user, _created = User.objects.get_or_create(username=f'link_attacker{attacker}', defaults={'role': 'parent'})
        client = APIClient()
        client.force_authenticate(user)
        return client.post('/api/v1/auth/account-links/', {'username': username, 'password': password}, format='json').status_code

    def test_guesses_from_many_accounts_are_counted_against_the_target(self):
        for attacker in range(4):
            for attempt in range(5):
                self.assertEqual(self.guess(attacker, f'xato{attempt}'), 400)
        self.assertEqual(self.guess(9, 'xato'), 429)
        self.assertEqual(self.guess(9, PASSWORD, 'LINK_VICTIM'), 429)  # boshqa harfda yozish hisoblagichni aylanib o'tmaydi

    def test_guesses_through_linking_and_login_share_one_limit(self):
        for attacker in range(4):
            for attempt in range(5):
                self.guess(attacker, f'xato{attempt}')
        response = APIClient().post('/api/v1/auth/login/', {'username': 'link_victim', 'password': PASSWORD}, format='json')
        self.assertEqual(response.status_code, 429)

    def test_correct_password_still_links(self):
        self.assertEqual(self.guess(1, 'xato'), 400)
        self.assertEqual(self.guess(1, PASSWORD), 201)


class CurrentPasswordGuessingTests(TestCase):
    """Ochiq qolgan seans egasi joriy parolni cheksiz sinab, akkauntni to'liq egallay olmasin."""

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user(username='session_owner', password=PASSWORD, role='parent')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def change(self, current: str) -> int:
        body = {'current_password': current, 'new_password': 'Yangi-Parol-2026!'}
        return self.api.post('/api/v1/auth/password/change/', body, format='json').status_code

    def test_every_current_password_check_shares_one_limit(self):
        for attempt in range(10):
            self.assertEqual(self.change(f'xato{attempt}'), 400)
        self.assertEqual(self.change(PASSWORD), 429)
        self.assertEqual(self.api.post('/api/v1/auth/2fa/enable/', {'password': PASSWORD}, format='json').status_code, 429)
        self.assertEqual(self.api.post('/api/v1/auth/2fa/disable/', {'password': PASSWORD}, format='json').status_code, 429)
        self.assertEqual(self.api.delete('/api/v1/auth/me/', {'password': PASSWORD}, format='json').status_code, 429)

    def test_correct_password_resets_the_count(self):
        for attempt in range(9):
            self.change(f'xato{attempt}')
        self.assertEqual(self.api.post('/api/v1/auth/2fa/disable/', {'password': PASSWORD}, format='json').status_code, 200)
        self.assertEqual(self.change('xato'), 400)

    def test_missing_password_is_not_a_guess(self):
        for _attempt in range(12):
            self.assertEqual(self.api.post('/api/v1/auth/2fa/disable/', {}, format='json').status_code, 400)
