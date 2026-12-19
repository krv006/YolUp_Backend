"""Login doim kichik harfda saqlanadi, kirishda harf kattaligi farq qilmaydi."""
from importlib import import_module

from django.apps import apps
from django.contrib.auth import authenticate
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

    def legacy(self, username, password=PASSWORD, **extra):
        """Qoida kiritilishidan oldin ochilgan, katta harfli login."""
        user = self.make(f'tmp{User.objects.count()}', password, **extra)
        User.objects.filter(pk=user.pk).update(username=username)
        user.refresh_from_db()
        return user

    def login(self, username, password=PASSWORD):
        return self.client.post('/api/v1/auth/login/', {'username': username, 'password': password}, format='json')

    def logged_in_as(self, username, password=PASSWORD):
        resp = self.login(username, password)
        self.assertEqual(resp.status_code, 200, resp.content)
        me = self.client.get('/api/v1/auth/me/', HTTP_AUTHORIZATION=f"Bearer {resp.json()['access']}")
        return me.json()['username']

    def test_any_letter_case_logs_in_and_the_name_is_lowercase(self):
        self.make('Kamron')
        for typed in ('Kamron', 'kamron', 'KAMRON', ' kamron '):
            self.assertEqual(self.logged_in_as(typed), 'kamron', typed)

    def test_wrong_password_and_inactive_account_are_still_refused(self):
        self.make('Kamron')
        self.make('Eski', is_active=False)
        self.assertEqual(self.login('kamron', 'boshqa').status_code, 401)
        self.assertEqual(self.login('eski').status_code, 401)

    def test_old_accounts_differing_only_by_case_stay_separate(self):
        self.legacy('Kamron', 'birinchi-parol-1')
        self.make('kamron', 'ikkinchi-parol-2')
        self.assertEqual(self.logged_in_as('Kamron', 'birinchi-parol-1'), 'Kamron')
        self.assertEqual(self.logged_in_as('kamron', 'ikkinchi-parol-2'), 'kamron')
        self.assertEqual(self.login('kamron', 'birinchi-parol-1').status_code, 401)  # aniq yozilgan login ustun
        self.assertEqual(self.logged_in_as('KAMRON', 'birinchi-parol-1'), 'Kamron')  # noaniq: parol hal qiladi

    def test_same_password_on_both_old_accounts_is_not_guessed(self):
        self.legacy('Kamron')
        self.make('kamron')
        self.assertEqual(self.login('KAMRON').status_code, 401)

    def test_legacy_username_with_an_at_sign(self):
        self.legacy('Ali@home')
        self.assertEqual(self.logged_in_as('ali@home'), 'Ali@home')

    def test_a_verified_email_wins_over_a_lookalike_legacy_username(self):
        self.legacy('Ali@example.com')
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
        self.assertEqual(self.client.get('/api/v1/auth/me/').json()['username'], 'kamron')
        old = self.legacy('KAMRON')  # harfi bilan farq qiladigan eski akkaunt: login o'zgarmaydi, profil saqlanaveradi
        self.client.force_authenticate(old)
        resp = self.client.patch('/api/v1/auth/me/', {'username': 'KAMRON', 'first_name': 'K'}, format='json')
        self.assertEqual((resp.status_code, resp.json()['username'], resp.json()['first_name']), (200, 'KAMRON', 'K'))
        self.assertEqual(self.client.patch('/api/v1/auth/me/', {'username': 'kamron'}, format='json').status_code, 400)

    def test_new_accounts_are_saved_in_lowercase(self):
        resp = self.client.post('/api/v1/auth/register/', {
            'username': 'YangiUser', 'password': PASSWORD, 'first_name': 'K', 'last_name': 'R', 'role': 'teacher'}, format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        teacher = User.objects.get(username='yangiuser')
        self.client.force_authenticate(teacher)
        free = self.client.get('/api/v1/auth/username-available/?username=YangiUser').json()
        self.assertFalse(free['available'])
        self.assertTrue(all(name == name.lower() for name in free['suggestions']), free)
        self.assertEqual(self.client.patch('/api/v1/auth/me/', {'username': 'BoshqaNom'}, format='json').json()['username'], 'boshqanom')

    def test_django_admin_accepts_the_old_capitalised_spelling(self):
        self.make('Kamron')
        self.assertEqual(authenticate(username='Kamron', password=PASSWORD).username, 'kamron')
        self.assertIsNone(authenticate(username='Yoqdir', password=PASSWORD))

    def test_migration_lowercases_old_names_but_never_merges_two_people(self):
        for name in ('Ali', 'VALI_7', 'hasan', 'Kamron', 'kamron'):
            self.legacy(name)
        module = import_module('apps.accounts.migrations.0029_lowercase_usernames')
        for _again in range(2):
            module.lowercase(apps, None)
            self.assertEqual(set(User.objects.values_list('username', flat=True)), {'ali', 'vali_7', 'hasan', 'Kamron', 'kamron'})
        self.assertEqual(self.logged_in_as('Ali'), 'ali')

    def test_account_linking_ignores_case(self):
        me = self.make('Kamron')
        self.make('Ustoz', role='teacher')
        self.client.force_authenticate(me)
        resp = self.client.post('/api/v1/auth/account-links/', {'username': 'ustoz', 'password': PASSWORD}, format='json')
        self.assertLess(resp.status_code, 300, resp.content)
