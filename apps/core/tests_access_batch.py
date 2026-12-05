"""Access log va `POST /api/v1/batch/` (2026-12-05)."""
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from apps.core.access_log import safe_query
from apps.lessons.models import Course


def make(username, role, **extra):
    user = User(username=username, role=role, **extra)
    user.set_password('StrongPass123!')
    user.save()
    return user


class AccessLogTests(TestCase):
    def setUp(self):
        self.user = make('al_t', User.Role.TEACHER, is_approved=True)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.user)}')

    def test_one_line_per_request_with_user_page_and_request_id(self):
        with self.assertLogs('apps.access', level='INFO') as logs:
            r = self.client.get('/api/v1/auth/me/?x=1', HTTP_X_CLIENT_PAGE='teacher/chats', HTTP_X_REQUEST_ID='abc123')
        self.assertEqual(r.status_code, 200)
        line = logs.output[-1]
        self.assertIn('GET /api/v1/auth/me/?x=1 200', line)
        self.assertIn(f'user={self.user.pk}', line)
        self.assertIn('page=teacher/chats', line)
        self.assertIn('rid=abc123', line)

    def test_anonymous_and_errors(self):
        with self.assertLogs('apps.access', level='INFO') as logs:
            APIClient().get('/api/v1/auth/me/')
        self.assertIn('401', logs.output[-1])
        self.assertIn('user=-', logs.output[-1])

    def test_secrets_in_query_are_hidden(self):
        self.assertEqual(safe_query('token=abc&page=2&password=x'), '?token=***&page=2&password=***')
        self.assertEqual(safe_query(''), '')

    def test_health_is_not_logged(self):
        with self.assertNoLogs('apps.access', level='INFO'):
            self.client.get('/api/health/')


class BatchTests(TestCase):
    def setUp(self):
        self.teacher = make('bt_t', User.Role.TEACHER, is_approved=True)
        self.other = make('bt_o', User.Role.TEACHER, is_approved=True)
        self.course = Course.objects.create(teacher=self.other, title='Begona')
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.teacher)}')

    def batch(self, *items, client=None):
        return (client or self.client).post('/api/v1/batch/', {'requests': list(items)}, format='json')

    def test_several_gets_in_one_request(self):
        r = self.batch(
            {'id': 'me', 'path': '/api/v1/auth/me/'},
            {'id': 'unread', 'path': '/api/v1/notifications/unread-count/'},
            {'path': '/api/v1/chat/rooms/?limit=5'},
        )
        self.assertEqual(r.status_code, 200, r.content)
        results = r.json()['results']
        self.assertEqual([x['id'] for x in results], ['me', 'unread', '2'])
        self.assertEqual([x['status'] for x in results], [200, 200, 200])
        self.assertEqual(results[0]['body']['username'], 'bt_t')
        self.assertIn('count', results[1]['body'])

    def test_each_item_has_its_own_permission_and_errors(self):
        r = self.batch(
            {'id': 'foreign', 'path': f'/api/v1/courses/{self.course.id}/students/'},
            {'id': 'missing', 'path': '/api/v1/yoq-manzil/'},
            {'id': 'ok', 'path': '/api/v1/auth/me/'},
        )
        results = {x['id']: x for x in r.json()['results']}
        self.assertIn(results['foreign']['status'], (403, 404))
        self.assertFalse(results['foreign']['body']['success'])
        self.assertEqual(results['missing']['status'], 404)
        self.assertEqual(results['ok']['status'], 200)

    def test_only_api_paths_and_limits(self):
        for bad in ('https://evil.example/api/v1/auth/me/', '/admin/', '/api/v1/batch/'):
            self.assertEqual(self.batch({'path': bad}).status_code, 400, bad)
        self.assertEqual(self.batch(*[{'path': '/api/v1/auth/me/'}] * 21).status_code, 400)
        self.assertEqual(self.client.post('/api/v1/batch/', {'requests': []}, format='json').status_code, 400)

    def test_needs_login_and_inner_requests_use_the_same_token(self):
        self.assertEqual(self.batch({'path': '/api/v1/auth/me/'}, client=APIClient()).status_code, 401)

    def test_non_json_response_is_refused(self):
        r = self.batch({'id': 'docs', 'path': '/api/v1/chat/files/00000000-0000-0000-0000-000000000000/'})
        self.assertEqual(r.json()['results'][0]['status'], 404)  # fayl yo'q — oddiy xato konverti


class AdminBatchTests(TestCase):
    """Admin panel (stats-yolup): `/api/admin/v1/...` yo'llari ham batch'da (2026-12-05)."""

    def setUp(self):
        self.admin = make('ab_admin', User.Role.ADMIN)
        self.student = make('ab_s', User.Role.STUDENT)

    def batch(self, user, url, *paths):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(user)}')
        return client.post(url, {'requests': [{'id': p, 'path': p} for p in paths]}, format='json')

    def test_panel_load_in_one_request(self):
        paths = ('/api/admin/v1/me', '/api/admin/v1/teachers/roster', '/api/admin/v1/support/tickets',
                 '/api/admin/v1/complaints', '/api/admin/v1/notifications', '/api/admin/v1/plans/overview')
        for url in ('/api/admin/v1/batch', '/api/v1/batch/'):
            r = self.batch(self.admin, url, *paths)
            self.assertEqual(r.status_code, 200, r.content)
            results = r.json()['results']
            self.assertEqual([x['id'] for x in results], list(paths))
            self.assertEqual([x['status'] for x in results], [200] * len(paths), [(x['id'], x['body']) for x in results])

    def test_inner_admin_endpoints_keep_their_own_permission(self):
        r = self.batch(self.student, '/api/admin/v1/batch', '/api/admin/v1/me')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['results'][0]['status'], 403)

    def test_batch_cannot_call_itself(self):
        for url in ('/api/admin/v1/batch', '/api/v1/batch/'):
            self.assertEqual(self.batch(self.admin, url, '/api/admin/v1/batch').status_code, 400)
