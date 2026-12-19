"""Login katta-kichik harfga bog'liq emas: `Kamron` akkauntiga `kamron` bilan ham kiriladi."""
from django.core.cache import cache
from rest_framework.test import APITestCase

from apps.accounts.models import User

PASSWORD = 'Sinov-parol-77'


class LoginCaseTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def make(self, username, password=PASSWORD, **extra):
        return User.objects.create_user(username=username, password=password, role=extra.pop('role', 'student'), **extra)

    def login(self, username, password=PASSWORD):
        return self.client.post('/api/v1/auth/login/', {'username': username, 'password': password}, format='json')

    def logged_in_as(self, username, password=PASSWORD):
        resp = self.login(username, password)
        self.assertEqual(resp.status_code, 200, resp.content)
        me = self.client.get('/api/v1/auth/me/', HTTP_AUTHORIZATION=f"Bearer {resp.json()['access']}")
        return me.json()['username']

    def test_any_letter_case_logs_in_and_the_name_is_kept(self):
        self.make('Kamron')
        for typed in ('Kamron', 'kamron', 'KAMRON', ' kamron '):
            self.assertEqual(self.logged_in_as(typed), 'Kamron', typed)

    def test_wrong_password_and_inactive_account_are_still_refused(self):
        self.make('Kamron')
        self.make('Eski', is_active=False)
        self.assertEqual(self.login('kamron', 'boshqa').status_code, 401)
        self.assertEqual(self.login('eski').status_code, 401)

    def test_old_accounts_differing_only_by_case_stay_separate(self):
        self.make('Kamron', 'birinchi-parol-1')
        self.make('kamron', 'ikkinchi-parol-2')
        self.assertEqual(self.logged_in_as('Kamron', 'birinchi-parol-1'), 'Kamron')
        self.assertEqual(self.logged_in_as('kamron', 'ikkinchi-parol-2'), 'kamron')
        self.assertEqual(self.login('kamron', 'birinchi-parol-1').status_code, 401)  # aniq yozilgan login ustun
        self.assertEqual(self.logged_in_as('KAMRON', 'birinchi-parol-1'), 'Kamron')  # noaniq: parol hal qiladi

    def test_same_password_on_both_old_accounts_is_not_guessed(self):
        self.make('Kamron')
        self.make('kamron')
        self.assertEqual(self.login('KAMRON').status_code, 401)

    def test_legacy_username_with_an_at_sign(self):
        self.make('Ali@home')
        self.assertEqual(self.logged_in_as('ali@home'), 'Ali@home')

    def test_a_verified_email_wins_over_a_lookalike_legacy_username(self):
        self.make('Ali@example.com')
        self.make('egasi', email='ali@example.com', email_verified=True)
        self.assertEqual(self.logged_in_as('ali@example.com'), 'egasi')

    def test_failures_in_any_case_share_one_limit(self):
        self.make('Kamron')
        for index in range(10):
            self.login('kamron' if index % 2 else 'KAMRON', 'boshqa')
        self.assertEqual(self.login('Kamron').status_code, 429)

    def test_a_new_account_cannot_differ_only_by_case(self):
        self.make('Kamron')
        resp = self.client.post('/api/v1/auth/register/', {
            'username': 'kamron', 'password': PASSWORD, 'first_name': 'K', 'last_name': 'R', 'role': 'student'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('username', resp.json()['error']['details'])

    def test_profile_can_be_saved_with_the_same_or_recased_username(self):
        me = self.make('Kamron')
        self.client.force_authenticate(me)
        self.assertEqual(self.client.patch('/api/v1/auth/me/', {'username': 'KAMRON'}, format='json').status_code, 200)
        self.make('kamron')  # harfi bilan farq qiladigan eski akkaunt
        resp = self.client.patch('/api/v1/auth/me/', {'username': 'KAMRON', 'first_name': 'K'}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_account_linking_ignores_case(self):
        me = self.make('Kamron')
        self.make('Ustoz', role='teacher')
        self.client.force_authenticate(me)
        resp = self.client.post('/api/v1/auth/account-links/', {'username': 'ustoz', 'password': PASSWORD}, format='json')
        self.assertLess(resp.status_code, 300, resp.content)
