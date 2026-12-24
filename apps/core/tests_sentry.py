"""Sentry ulanishi (2026-12-24): DSN bo'lmasa o'chiq; xato yetib boradi, token va shaxsiy ma'lumot bormaydi."""
import json
import logging
from unittest import mock

import sentry_sdk
from channels.testing import HttpCommunicator
from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase, TransactionTestCase
from sentry_sdk.transport import Transport

from apps.core import sentry
from apps.core.management.commands.run_scheduler import JOBS
from apps.core.views import HealthView
from root.asgi import application

DSN = 'https://public@o0.ingest.de.sentry.io/1'
JWT = '.'.join(['eyJhbGciOiJIUzI1NiJ9', 'eyJ1c2VyX2lkIjoiMSJ9', 's1gnatureS1gnature'])


class Capture(Transport):
    def __init__(self):
        super().__init__({})
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)

    def items(self, kind):
        return [item.payload.json for envelope in self.envelopes for item in envelope.items if item.type == kind]

    def kinds(self):
        return {item.type for envelope in self.envelopes for item in envelope.items}


class SentryCase:
    def start(self, **env):
        self.transport = Capture()
        self.addCleanup(sentry_sdk.get_global_scope().set_client, None)
        self.assertTrue(sentry.init_sentry({'SENTRY_DSN': DSN, **env}, transport=self.transport))

    def sent(self, kind='event'):
        sentry_sdk.flush()
        return self.transport.items(kind)


class SentrySetupTests(SentryCase, SimpleTestCase):
    def test_nothing_starts_without_a_dsn(self):
        with mock.patch.object(sentry_sdk, 'init') as init:
            self.assertFalse(sentry.init_sentry({}))
            self.assertFalse(sentry.init_sentry({'SENTRY_DSN': '  '}))
        init.assert_not_called()

    def test_a_logged_exception_becomes_one_event(self):
        self.start(DJANGO_ENV='prod')
        try:
            raise ZeroDivisionError
        except ZeroDivisionError:
            logging.getLogger('apps').exception('scheduler: sinov xato bilan tugadi')
        [event] = self.sent()
        self.assertEqual(event['environment'], 'production')
        self.assertEqual(event['tags']['server_role'], 'app')
        self.assertEqual(event['server_name'], 'app')  # kompyuter/konteyner nomi emas

    def test_info_logs_are_not_shipped(self):
        self.start()
        logging.getLogger('apps').info('foydalanuvchi kirdi')
        sentry_sdk.flush()
        self.assertEqual(self.transport.envelopes, [])

    def test_warnings_go_to_sentry_logs_without_secrets_or_ip(self):
        self.start()
        email, ip = '@'.join(['ali', 'example.com']), '.'.join(['203', '0', '113', '5'])
        logging.getLogger('apps.access').warning('GET /api/v1/lessons/ 200 1500ms ip=%s email=%s', ip, email)
        sentry_sdk.flush()
        logs = json.dumps(self.transport.items('log'))
        self.assertIn('/api/v1/lessons/', logs)  # sekin so'rov ko'rinadi
        self.assertNotIn(ip, logs)
        self.assertNotIn(email, logs)
        self.assertEqual(self.transport.items('event'), [])  # ogohlantirish issue ochmaydi

    def test_browser_versions_survive_ip_removal(self):
        ip = '.'.join(['203', '0', '113', '5'])
        cleaned = sentry._clean(f'Chrome/130.0.0.0 http://{ip}/x, {ip}.')
        self.assertIn('Chrome/130.0.0.0', cleaned)
        self.assertNotIn(ip, cleaned)

    def test_access_log_lines_do_not_open_issues(self):
        """500 ning o'zi stack bilan yuboriladi, o'chiq integratsiyaning 503 javobi xato emas."""
        self.start()
        ip = '.'.join(['203', '0', '113', '5'])
        logging.getLogger('apps.access').error('POST /api/v1/x/ 503 3ms user=- ip=%s', ip)
        self.assertEqual(self.sent(), [])
        logging.getLogger('apps').error('boshqa xato')
        [event] = self.sent()
        self.assertNotIn(ip, json.dumps(event))  # oldingi qator breadcrumb'da IP'siz

    def test_tokens_and_personal_data_are_removed(self):
        self.start()
        log = logging.getLogger('apps')
        # sirlar ishlash paytida yig'iladi: stack'dagi manba qatorida tayyor holda turmasin
        token, email, phone = '-'.join(['sirli', 'token', '123']), '@'.join(['ali', 'example.com']), '+' + '998901234567'
        bot = 'bot123456:' + 'AAEhBOweik6ad9ab-ZpQk_abcdefgh'
        log.info('WebSocket /ws/notifications/?token=%s ulandi', token)
        log.error('yuborilmadi: %s %s %s https://api.telegram.org/%s/x', email, phone, JWT, bot)
        log.error('manzil /stream/?sig=%s rad etildi', token)
        first, second = self.sent()
        body = json.dumps([first, second])
        for secret in (token, email, phone[1:], JWT, bot[3:]):
            self.assertNotIn(secret, body)
        self.assertIn('yuborilmadi', body)

    def test_a_broken_dsn_does_not_stop_the_site(self):
        self.addCleanup(sentry_sdk.get_global_scope().set_client, None)
        self.assertFalse(sentry.init_sentry({'SENTRY_DSN': 'not-a-dsn'}))

    def test_bodies_variables_and_sql_values_are_not_collected(self):
        self.start()
        collected = sentry_sdk.get_client().options['data_collection']
        self.assertEqual(collected['http_bodies'], [])
        self.assertFalse(collected['user_info'])
        self.assertFalse(collected['stack_frame_variables'])
        self.assertFalse(collected['database_query_data'])

    def test_health_checks_are_not_traced(self):
        sampler = sentry.make_traces_sampler(0.2)
        self.assertEqual(sampler({'asgi_scope': {'type': 'http', 'path': '/api/health/'}}), 0)
        self.assertEqual(sampler({'asgi_scope': {'type': 'http', 'path': '/api/v1/lessons/'}}), 0.2)

    def test_scheduler_reports_that_it_is_alive(self):
        self.assertIn('sentry_heartbeat', [job[0] for job in JOBS])
        self.start()
        call_command('sentry_heartbeat')
        [checkin] = self.sent('check_in')
        self.assertEqual((checkin['monitor_slug'], checkin['status']), ('yolup-scheduler', 'ok'))


class SentryRequestTests(SentryCase, TransactionTestCase):
    async def test_an_unhandled_view_error_arrives_without_request_secrets(self):
        self.start()
        # access log ham ishlasin: 500 baribir BITTA hodisa bo'lib borishi kerak
        with mock.patch('apps.core.access_log.SKIP_PREFIXES', ()), \
                mock.patch.object(HealthView, 'get', side_effect=RuntimeError('kaboom')):
            client = HttpCommunicator(
                application, 'GET', '/api/health/?token=sirli-query',
                headers=[
                    (b'host', b'testserver'), (b'authorization', b'Bearer sirli-header'),
                    (b'cookie', b'sessionid=sirli-cookie'), (b'x-forwarded-for', b'203.0.113.9'), (b'x-request-id', b'rid-7f3a'),
                ],
            )
            response = await client.get_response(timeout=10)
        self.assertEqual(response['status'], 500)
        [event] = self.sent()
        body = json.dumps(event)
        self.assertIn('kaboom', body)
        self.assertIn('/api/health/', event['request']['url'])
        self.assertEqual(event['tags']['request_id'], 'rid-7f3a')  # frontend yuborgan ID bo'yicha topiladi
        for secret in ('sirli-query', 'sirli-header', 'sirli-cookie', '203.0.113.9'):
            self.assertNotIn(secret, body)


class SentryCorsTests(SimpleTestCase):
    def test_the_web_app_may_send_trace_headers(self):
        response = self.client.options(
            '/api/health/', HTTP_ORIGIN=settings.CORS_ALLOWED_ORIGINS[0],
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET', HTTP_ACCESS_CONTROL_REQUEST_HEADERS='sentry-trace, baggage',
        )
        allowed = response['access-control-allow-headers']
        self.assertIn('sentry-trace', allowed)
        self.assertIn('baggage', allowed)
