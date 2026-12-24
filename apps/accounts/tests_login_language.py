"""Kirish ekranida tanlangan til kirgandan keyin saqlanib qoladi (2026-12-24).

Mijozlar har so'rovda `Accept-Language` yuboradi va kirgach `/auth/me/` dagi `preferred_language` ga o'tadi:
u standart 'uz' bo'lib qolsa, inglizcha kirgan foydalanuvchi o'zbekchaga qaytib qolardi."""
from django.core.cache import cache
from rest_framework.test import APITestCase

from apps.accounts.models import User


class LoginLanguageTests(APITestCase):
    def setUp(self):
        cache.clear()  # login throttle hisoblagichi testlararo o'tadi
        self.user = User(username='til_user', role=User.Role.STUDENT)
        self.user.set_password('parol-12345')
        self.user.save()

    def login(self, language=None):
        headers = {'HTTP_ACCEPT_LANGUAGE': language} if language else {}
        resp = self.client.post('/api/v1/auth/login/', {'username': 'til_user', 'password': 'parol-12345'}, **headers)
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()['access']

    def language_after_login(self, language=None):
        token = self.login(language)
        return self.client.get('/api/v1/auth/me/', HTTP_AUTHORIZATION=f'Bearer {token}').json()['preferred_language']

    def stored(self, value):
        User.objects.filter(pk=self.user.pk).update(preferred_language=value)

    def test_the_language_chosen_on_the_login_screen_survives_login(self):
        self.assertEqual(self.language_after_login('en'), 'en')

    def test_switching_back_to_uzbek_on_the_login_screen_wins_too(self):
        self.stored('ru')
        self.assertEqual(self.language_after_login('uz-UZ,uz;q=0.9'), 'uz')

    def test_without_a_header_the_saved_choice_stays(self):
        self.stored('ru')
        self.assertEqual(self.language_after_login(), 'ru')

    def test_an_unsupported_language_is_ignored(self):
        self.stored('ru')
        self.assertEqual(self.language_after_login('fr-FR,fr;q=0.9'), 'ru')
