"""Ilova bilan tanishtirish oynasi bir marta chiqadi: belgisi akkauntda saqlanadi, qayta kirish yoki boshqa telefon uni tiklamaydi."""
from django.test import TestCase
from rest_framework.test import APIClient

from .models import User


class AppTourTests(TestCase):
    def api(self, user):
        client = APIClient()
        client.force_authenticate(User.objects.get(pk=user.pk))
        return client

    def test_seen_tour_stays_seen_for_every_role(self):
        for role in (User.Role.TEACHER, User.Role.STUDENT, User.Role.PARENT):
            with self.subTest(role=role):
                user = User.objects.create_user(f'tour_{role}', password='x', role=role, is_approved=True)
                self.assertIs(self.api(user).get('/api/v1/auth/me/').data['app_tour_seen'], False)
                response = self.api(user).patch('/api/v1/auth/me/', {'app_tour_seen': True}, format='json')
                self.assertEqual(response.status_code, 200)
                self.assertIs(self.api(user).get('/api/v1/auth/me/').data['app_tour_seen'], True)

    def test_a_wrong_value_is_refused(self):
        user = User.objects.create_user('tour_bad', password='x', role=User.Role.STUDENT)
        for value in (None, [], {}, 'balki', 7):
            with self.subTest(value=value):
                response = self.api(user).patch('/api/v1/auth/me/', {'app_tour_seen': value}, format='json')
                self.assertEqual(response.status_code, 400)
