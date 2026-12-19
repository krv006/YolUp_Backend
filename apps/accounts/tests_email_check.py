"""Xato yozilgan email kod yuborilmasdan oldin aniqlanadi (2026-12-19)."""
import smtplib
from unittest import mock

import dns.resolver
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.core import email_check

URL = '/api/v1/auth/register/email/request/'


class EmailCheckTests(APITestCase):
    def setUp(self):
        cache.clear()

    def ask(self, email, url=URL):
        return self.client.post(url, {'email': email}, format='json')

    def refused(self, email, suggestion=None, url=URL):
        r = self.ask(email, url)
        body = r.json()
        self.assertEqual((r.status_code, body['error']['code']), (400, 'email_invalid'), (email, body))
        self.assertTrue(body['error']['details']['email'][0])
        self.assertEqual(body['error']['details'].get('suggestion'), suggestion, email)
        self.assertEqual(len(mail.outbox), 0)
        return body['error']['message']

    def test_typos_are_refused_with_a_suggestion(self):
        for wrong in ('ali.valiyev@gmial.com', 'ali.valiyev@gmail', 'ali.valiyev@gmail.con', 'ali.valiyev@gmail,com', 'ali.valiyev @gmail.com'):
            self.assertIn('ali.valiyev@gmail.com', self.refused(wrong, 'ali.valiyev@gmail.com'))
        self.refused('ali@mail.ry', 'ali@mail.ru')

    def test_broken_and_impossible_addresses(self):
        for wrong in ('', 'ali', 'ali@', '@gmail.com', 'ali@@gmail.com', 'abc@gmail.com', 'ali_valiyev@gmail.com'):
            self.refused(wrong)

    def test_good_addresses_get_a_code(self):
        good = ('ali.valiyev@gmail.com', 'ali.valiyev+dars@gmail.com', 'a@mail.ru', 'ali@ymail.com', 'ali@mail.com', 'ali@tuit.uz')
        for email in good:
            self.assertEqual(self.ask(email).status_code, 200, email)
        self.assertEqual(len(mail.outbox), len(good))

    def test_profile_reset_and_register_use_the_same_check(self):
        self.refused('ali.valiyev@gmial.com', 'ali.valiyev@gmail.com', '/api/v1/auth/password/reset/request/')
        user = User.objects.create_user(username='em_u', password='Parol123!x', email='ali.valiyev@gmial.com')
        self.client.force_authenticate(user)
        self.refused('ali.valiyev@gmial.com', 'ali.valiyev@gmail.com', '/api/v1/auth/me/email/request/')
        self.refused('', 'ali.valiyev@gmail.com', '/api/v1/auth/email/send-code/')

    def test_mailbox_refused_by_the_server(self):
        def refuse(code, text):
            error = smtplib.SMTPRecipientsRefused({'ali.valiyev@gmail.com': (code, text)})
            with mock.patch('django.core.mail.EmailMultiAlternatives.send', side_effect=error):
                return self.ask('ali.valiyev@gmail.com')

        r = refuse(550, b'5.1.1 The email account does not exist')
        self.assertEqual((r.status_code, r.json()['error']['code']), (400, 'email_invalid'), r.content)
        r = refuse(550, b'5.4.5 Daily user sending limit exceeded')  # manzil emas, yuboruvchi muammosi
        self.assertEqual((r.status_code, r.json()['error']['code']), (502, 'email_failed'), r.content)


@override_settings(EMAIL_DNS_CHECK=True)
class DomainTests(APITestCase):
    def setUp(self):
        cache.clear()

    def resolve(self, **answers):
        def fake(_self, name, kind='A', *args, **kwargs):
            answer = answers.get(kind, dns.resolver.NoAnswer())
            if isinstance(answer, Exception):
                raise answer
            return answer
        return mock.patch.object(dns.resolver.Resolver, 'resolve', fake)

    def test_answers(self):
        mx = [mock.Mock(exchange='mx.yolup.uz.')]
        for answers, expected in (
            ({'MX': mx}, True), ({'A': ['1.2.3.4']}, True), ({}, False), ({'MX': [mock.Mock(exchange='.')]}, False),
            ({'MX': dns.resolver.NXDOMAIN()}, False), ({'MX': dns.resolver.LifetimeTimeout(timeout=3, errors=[])}, True),
            ({'MX': dns.resolver.NoNameservers()}, True),
        ):
            cache.clear()
            with self.resolve(**answers):
                self.assertEqual(email_check.domain_accepts_mail('yolup.uz'), expected, answers)

    def test_unknown_domain_message(self):
        with self.resolve(MX=dns.resolver.NXDOMAIN()):
            r = self.client.post(URL, {'email': 'ali@yoqdomen.uz'}, format='json')
        self.assertEqual((r.status_code, r.json()['error']['code']), (400, 'email_invalid'))
        self.assertIn('yoqdomen.uz', r.json()['error']['message'])
