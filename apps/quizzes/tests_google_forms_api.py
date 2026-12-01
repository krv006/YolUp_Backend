"""Google Forms'dan to'g'ri javoblar bilan import (OAuth + Forms API) — Google javoblari mocklanadi."""
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.tests import login, register

from . import google_forms_api as gfa

EDIT = 'https://docs.google.com/forms/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBcDe/edit'
FORM_ID = '1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBcDe'
BACK = 'http://localhost:5173/teacher/tests'


def _form():
    def radio(title, options, correct=None, kind='RADIO'):
        question = {'choiceQuestion': {'type': kind, 'options': [{'value': o} if o != '*other*' else {'isOther': True} for o in options]}}
        if correct:
            question['grading'] = {'pointValue': 1, 'correctAnswers': {'answers': [{'value': c} for c in correct]}}
        return {'title': title, 'questionItem': {'question': question}}
    return {'info': {'title': 'Kvadrat tenglamalar', 'documentTitle': 'doc'}, 'settings': {'quizSettings': {'isQuiz': True}}, 'items': [
        {'title': 'Bo\'lim', 'pageBreakItem': {}},
        radio('x^2-5x+6=0 ildizlari yig\'indisi?', ['5', '6', '-5'], ['5']),
        radio('Qaysilari tub?', ['2', '4', '7'], ['2', '7'], kind='CHECKBOX'),
        radio('Dropdown savol', ['a', 'b', '*other*'], ['b'], kind='DROP_DOWN'),
        radio('Javobi belgilanmagan', ['x', 'y']),
        {'title': 'Ismingiz', 'questionItem': {'question': {'textQuestion': {}}}},
        {'title': 'Jadval', 'questionGroupItem': {'questions': []}},
        radio('Bitta variantli', ['faqat bitta'], ['faqat bitta']),
    ]}


class ConvertTests(APITestCase):
    def test_edit_url_parsing(self):
        self.assertEqual(gfa.form_id_from_url(EDIT), FORM_ID)
        self.assertEqual(gfa.form_id_from_url(EDIT.replace('/forms/d/', '/forms/u/1/d/')), FORM_ID)
        for bad in ('', 'https://docs.google.com/forms/d/e/1FAIpQLSfT34RH1zzLkYm_B8G2N_zttSY64XNcJ_qxibr/viewform', 'https://example.com/forms/d/' + FORM_ID):
            with self.assertRaises(Exception):
                gfa.form_id_from_url(bad)

    def test_convert_takes_correct_answers_and_flags_the_rest(self):
        out = gfa.convert(_form())
        self.assertEqual(out['title'], 'Kvadrat tenglamalar')
        by_text = {q['text']: q for q in out['questions']}
        single = by_text["x^2-5x+6=0 ildizlari yig'indisi?"]
        self.assertEqual((single['type'], [o['is_correct'] for o in single['options']]), ('single', [True, False, False]))
        multi = by_text['Qaysilari tub?']
        self.assertEqual((multi['type'], [o['is_correct'] for o in multi['options']]), ('multiple', [True, False, True]))
        drop = by_text['Dropdown savol']
        self.assertEqual([o['text'] for o in drop['options']], ['a', 'b'])  # "Boshqa" varianti tashlanadi
        self.assertEqual(drop['type'], 'single')
        self.assertEqual([q['order'] for q in out['questions']], [0, 1, 2, 3])
        # savol raqamlari formadagi savollar tartibida (sahifa bo'luvchi sanalmaydi): 4=javobsiz, 5=matn, 6=jadval, 7=bitta variant
        self.assertIn({'question_number': 4, 'reason': 'answer_not_detected'}, out['warnings'])
        self.assertIn({'question_number': 5, 'reason': 'unsupported_type'}, out['warnings'])
        self.assertIn({'question_number': 6, 'reason': 'unsupported_type'}, out['warnings'])
        self.assertIn({'question_number': 7, 'reason': 'not_enough_options'}, out['warnings'])


NONCE = 'n0nce_Abcdefghijklmnopqrst-12'


def _resp(status=200, body=None):
    response = Mock()
    response.status_code = status
    response.json.return_value = body or {}
    response.text = str(body)
    return response


@override_settings(GOOGLE_FORMS_CLIENT_ID='cid.apps.googleusercontent.com', GOOGLE_FORMS_CLIENT_SECRET='sec',
                   GOOGLE_FORMS_REDIRECT_URI='https://api.test/api/v1/quizzes/google-forms/callback/')
class OAuthFlowTests(APITestCase):
    def setUp(self):
        cache.clear()  # natijalar keshda turadi, testlar bir-biriga aralashmasin
        register(self.client, 'gf_teacher', 'teacher')
        self.token = login(self.client, 'gf_teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token}')

    def connect(self, **extra):
        return self.client.post('/api/v1/quizzes/google-forms/connect/', {'url': EDIT, 'nonce': NONCE, **extra}, format='json')

    def state(self):
        return parse_qs(urlparse(self.connect().json()['auth_url']).query)['state'][0]

    def callback(self, **params):
        self.client.credentials()  # Google qaytarganda Authorization sarlavhasi yo'q
        response = self.client.get('/api/v1/quizzes/google-forms/callback/', params)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token}')
        return response

    def poll(self, nonce=NONCE):
        return self.client.get(f'/api/v1/quizzes/google-forms/result/{nonce}/').json()

    def google_ok(self, form=None):
        return patch('apps.quizzes.google_forms_api.requests.post', return_value=_resp(200, {'access_token': 'tok'})), \
            patch('apps.quizzes.google_forms_api.requests.get', return_value=_resp(200, form or _form()))

    def test_status_follows_settings(self):
        self.assertTrue(self.client.get('/api/v1/quizzes/google-forms/status/').json()['enabled'])
        with override_settings(GOOGLE_FORMS_CLIENT_SECRET=''):
            self.assertFalse(self.client.get('/api/v1/quizzes/google-forms/status/').json()['enabled'])

    def test_connect_builds_google_url_and_validates_input(self):
        parsed = urlparse(self.connect().json()['auth_url'])
        query = parse_qs(parsed.query)
        self.assertEqual(f'{parsed.scheme}://{parsed.netloc}{parsed.path}', gfa.AUTH_URL)
        self.assertEqual(query['client_id'], ['cid.apps.googleusercontent.com'])
        self.assertEqual(query['scope'], [gfa.SCOPE])
        self.assertEqual(query['redirect_uri'], ['https://api.test/api/v1/quizzes/google-forms/callback/'])
        self.assertEqual(self.connect(nonce='qisqa').status_code, 400)
        self.assertEqual(self.connect(nonce=None).status_code, 400)
        self.assertEqual(self.connect(url='https://docs.google.com/forms/d/e/1FAIpQLSfT34RH1zzLkYm_B8G2N_zttSY64XNcJ_qxibr/viewform').status_code, 400)
        with override_settings(GOOGLE_FORMS_CLIENT_ID=''):
            self.assertEqual(self.connect().status_code, 400)

    def test_student_cannot_connect(self):
        register(self.client, 'gf_student', 'student')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login(self.client, 'gf_student')}")
        self.assertEqual(self.connect().status_code, 403)

    def test_pending_until_google_returns_then_ready_with_answers_for_the_same_teacher_only(self):
        state = self.state()
        self.assertEqual(self.poll(), {'status': 'pending'})
        post, get = self.google_ok()
        with post as post_mock, get as get_mock:
            response = self.callback(code='abc', state=state)
        self.assertEqual(post_mock.call_args.kwargs['data']['code'], 'abc')
        self.assertEqual(get_mock.call_args.args[0], gfa.FORMS_URL.format(form_id=FORM_ID))
        self.assertEqual(get_mock.call_args.kwargs['headers'], {'Authorization': 'Bearer tok'})
        self.assertEqual((response.status_code, response['Referrer-Policy'], response['Cache-Control']), (200, 'no-referrer', 'no-store'))
        ready = self.poll()
        self.assertEqual(ready['status'], 'ready')
        self.assertEqual([o['is_correct'] for o in ready['preview']['questions'][0]['options']], [True, False, False])
        register(self.client, 'gf_other', 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login(self.client, 'gf_other')}")
        self.assertEqual(self.client.get(f'/api/v1/quizzes/google-forms/result/{NONCE}/').status_code, 400)

    def test_errors_are_reported_through_polling(self):
        state = self.state()
        self.callback(error='access_denied', state=state)
        self.assertEqual(self.poll()['status'], 'error')
        with patch('apps.quizzes.google_forms_api.requests.post', return_value=_resp(200, {'access_token': 't'})), \
                patch('apps.quizzes.google_forms_api.requests.get', return_value=_resp(403, {'error': 'x'})):
            self.callback(code='c', state=state)
        self.assertIn('kirish huquqingiz', self.poll()['error'])
        with patch('apps.quizzes.google_forms_api.requests.post', return_value=_resp(400, {'error': 'invalid_grant'})):
            self.callback(code='c', state=state)
        self.assertEqual(self.poll()['status'], 'error')

    def test_form_without_supported_questions_is_reported(self):
        state = self.state()
        empty = {'info': {'title': 'x'}, 'items': [{'title': 'Ism', 'questionItem': {'question': {'textQuestion': {}}}}]}
        post, get = self.google_ok(empty)
        with post, get:
            self.callback(code='c', state=state)
        self.assertEqual(self.poll()['status'], 'error')

    def test_tampered_state_is_rejected(self):
        self.assertEqual(self.callback(code='c', state='garbage').status_code, 400)
        self.assertEqual(self.poll(), {'status': 'pending'})

    def test_post_saves_a_draft_quiz_with_correct_answers(self):
        state = self.state()
        post, get = self.google_ok()
        with post, get:
            self.callback(code='c', state=state)
        response = self.client.post(f'/api/v1/quizzes/google-forms/result/{NONCE}/', {'topic': 'Algebra', 'subject': 'math'}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body['status'], 'draft')
        self.assertEqual([o['is_correct'] for o in body['questions'][0]['options']], [True, False, False])
        self.assertTrue(any(w['reason'] == 'answer_not_detected' for w in body['warnings']))  # javobsiz savol ogohlantirishi

    def test_post_before_google_finished_is_rejected(self):
        self.assertEqual(self.client.post(f'/api/v1/quizzes/google-forms/result/{NONCE}/', {'topic': 'x'}, format='json').status_code, 400)
