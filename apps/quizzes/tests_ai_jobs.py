"""AI bilan test yaratish: tashqi Test-creator xizmati bilan integratsiya (HTTP so'rovlar soxta)."""
import json
import shutil
import tempfile
from datetime import timedelta
from io import StringIO
from unittest.mock import MagicMock, patch

import requests
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.notifications.models import Notification

from . import tc_client
from .models import AiQuizJob, Quiz
from .tests_question_types import QuizTestBase

TC_ON = dict(
    TEST_CREATOR_URL='http://tc-api:8000/api/v1', TEST_CREATOR_EMAIL='svc@edu.uz',
    TEST_CREATOR_PASSWORD='x' * 12, TEST_CREATOR_GIVE_UP_MINUTES=45,
)

EXPORT = {
    'title': 'Quadratic equations',
    'questions': [
        {'order': 1, 'question_text': '2+2 = ?', 'question_type': 'multiple_choice', 'points': 1,
         'options': [{'label': 'A', 'text': '3'}, {'label': 'B', 'text': '4'}], 'correct_options': ['B']},
        {'order': 2, 'question_text': 'x^2 = 9, x = ?', 'question_type': 'multiple_choice', 'points': 2,
         'options': [{'label': 'A', 'text': '3'}, {'label': 'B', 'text': '5'}], 'correct_options': ['A']},
    ],
}


def reply(status=200, body=None, content=None):
    mock = MagicMock()
    mock.status_code = status
    mock.json.return_value = body if body is not None else {}
    mock.text = json.dumps(body) if body is not None else ''
    mock.content = content if content is not None else b''
    return mock


class FakeTestCreator:
    """Test-creator HTTP API'sining qisqa nusxasi. `requests.request` o'rniga qo'yiladi."""

    def __init__(self):
        self.calls = []
        self.registered = True           # False: birinchi login 401 beradi
        self.extraction = 'done'         # status endpoint qaytaradigan holat
        self.extraction_error = None
        self.export = json.dumps(EXPORT).encode()
        self.generate_status = 200
        self.approve_status = 200        # POST /tests/{id}/approve javobi (409 — rad etilgan savol bor)
        self.test_state = 'ready'        # GET /tests/{id} qaytaradigan holat: generating | ready | partial | failed
        self.test_error = None
        self.register_status = 201       # /auth/register javobi (403 — ro'yxatdan o'tish yopiq)
        self.upload_params = None

    def __call__(self, method, url, **kwargs):
        path = url.split('/api/v1', 1)[1]
        self.calls.append((method, path))
        if path == '/auth/login':
            if not self.registered:
                return reply(401, {'detail': 'Invalid email or password'})
            return reply(200, {'access_token': 'tok'})
        if path == '/auth/register':
            if self.register_status >= 400:
                return reply(self.register_status, {'detail': 'Ro\'yxatdan o\'tish yopilgan.'})
            self.registered = True
            return reply(201, {'access_token': 'tok'})
        assert kwargs['headers']['Authorization'] == 'Bearer tok'
        if path == '/subjects':
            return reply(200, [{'id': 'sub-math', 'code': 'MATH'}, {'id': 'sub-gen', 'code': 'GENERAL'}])
        if path == '/documents':
            self.upload_params = kwargs.get('params')
            return reply(201, {'id': 'doc-1'})
        if path == '/documents/doc-1/process':
            return reply(202, {'job_id': 'j'})
        if path == '/documents/doc-1/status':
            return reply(200, {
                'extraction_status': self.extraction, 'error_message': self.extraction_error,
            })
        if path == '/standards':
            return reply(200, [
                {'id': 'std-sat', 'code': 'DIGITAL_SAT', 'name': 'SAT'},
                {'id': 'std-uzbmb', 'code': 'UZBMB', 'name': 'UZBMB'},
            ])
        if path == '/standards/std-uzbmb/versions':  # eng yangisi birinchi
            return reply(200, [{'id': 'ver-1', 'version_label': '2026'}, {'id': 'ver-old', 'version_label': '2024'}])
        if path == '/blueprints':
            self.blueprint_payload = kwargs['json']
            return reply(201, {'id': 'bp-1'})
        if path == '/tests/generate':
            if self.generate_status >= 400:
                return reply(self.generate_status, {'detail': 'boom'})
            return reply(202, {'id': 'test-1', 'status': 'generating'})
        if path == '/tests/test-1':
            return reply(200, {'id': 'test-1', 'status': self.test_state, 'error_message': self.test_error})
        if path == '/tests/test-1/approve':
            assert method == 'POST'
            if self.approve_status >= 400:
                return reply(self.approve_status, {'detail': "Testda rad etilgan savol bor."})
            return reply(200, {'id': 'test-1', 'review_status': 'approved'})
        if path == '/tests/test-1/export':
            assert method == 'GET'
            assert ('POST', '/tests/test-1/approve') in self.calls, 'eksportdan oldin tasdiqlash kerak' and kwargs['params'] == {'format': 'json', 'mode': 'teacher'}
            return reply(200, content=self.export)
        raise AssertionError(f'kutilmagan so\'rov: {method} {path}')


@override_settings(**TC_ON)
class AiQuizJobTests(QuizTestBase):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        tc_client._state['token'] = None
        self.fake = FakeTestCreator()
        patcher = patch('apps.quizzes.tc_client.requests.request', side_effect=self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def upload(self, name='material.pdf', size=2048):
        return SimpleUploadedFile(name, b'%PDF-1.4 ' + b'x' * size, content_type='application/pdf')

    def start(self, **extra):
        self.auth(self.teacher_token)
        data = {'file': self.upload(), 'topic': 'Kvadrat tenglamalar', 'standard': 'uzbmb',
                'question_count': 10, 'course': self.course_id, **extra}
        return self.client.post('/api/v1/quizzes/ai-generate/', data, format='multipart')

    def sync(self):
        call_command('sync_ai_quizzes', stdout=StringIO())

    # ── yaratish ──────────────────────────────────────────────────────

    def test_start_returns_202_and_queues_a_job(self):
        resp = self.start()
        self.assertEqual(resp.status_code, 202, resp.content)
        body = resp.json()
        self.assertEqual((body['status'], body['standard'], body['question_count']), ('queued', 'uzbmb', 10))
        self.assertIsNone(body['quiz'])
        self.assertEqual(self.fake.calls, [])  # so'rov ichida xizmatga murojaat yo'q

    def test_language_is_always_sent_to_the_service(self):
        # Xizmat 2026-10-21 dan `language` ni MAJBURIY talab qiladi (usiz 422) — bermasak standartga qarab olinadi
        self.start()
        self.sync()
        self.assertEqual(self.fake.blueprint_payload['language'], 'uz')  # uzbmb -> o'zbekcha
        self.assertEqual(self.start().json()['language'], '')  # javobda tanlanmagan til bo'sh

    def test_teacher_chosen_language_wins_and_bad_language_is_refused(self):
        resp = self.start(language='ru')
        self.assertEqual((resp.status_code, resp.json()['language']), (202, 'ru'))
        self.sync()
        self.assertEqual(self.fake.blueprint_payload['language'], 'ru')
        self.assertEqual(self.start(language='de').status_code, 400)

    def test_default_language_per_standard(self):
        from apps.quizzes import tc_client as client

        self.assertEqual(client.DEFAULT_LANGUAGES, {'uzbmb': 'uz', 'ielts': 'en', 'sat': 'en'})

    def test_disabled_without_service_url(self):
        with override_settings(TEST_CREATOR_URL=''):
            resp = self.start()
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(AiQuizJob.objects.count(), 0)

    def test_student_and_parent_cannot_start(self):
        for token in (self.child_token, self.parent_token):
            self.auth(token)
            resp = self.client.post('/api/v1/quizzes/ai-generate/', {
                'file': self.upload(), 'topic': 'X', 'standard': 'sat', 'course': self.course_id,
            }, format='multipart')
            self.assertEqual(resp.status_code, 403)

    def test_validation(self):
        self.assertEqual(self.start(file=self.upload('virus.exe')).status_code, 400)
        self.assertEqual(self.start(question_count=2).status_code, 400)
        self.assertEqual(self.start(question_count=200).status_code, 400)
        self.assertEqual(self.start(standard='toefl').status_code, 400)
        self.assertEqual(self.start(topic='  ').status_code, 400)
        self.auth(self.teacher_token)
        no_file = self.client.post('/api/v1/quizzes/ai-generate/', {
            'topic': 'X', 'standard': 'sat', 'course': self.course_id}, format='multipart')
        self.assertEqual(no_file.status_code, 400)

    def test_job_without_group_and_subject_is_allowed(self):
        self.assertEqual(self.start(course='', subject='').status_code, 202)  # guruh ham fan ham ixtiyoriy (2026-11-10)

    def test_subject_only_job_is_allowed(self):
        resp = self.start(course='', subject='math')
        self.assertEqual(resp.status_code, 202, resp.content)

    def test_foreign_course_rejected(self):
        from apps.accounts.tests import login, register
        register(self.client, 't2', 'teacher')
        other = login(self.client, 't2')
        self.auth(other)
        resp = self.client.post('/api/v1/quizzes/ai-generate/', {
            'file': self.upload(), 'topic': 'X', 'standard': 'sat', 'course': self.course_id,
        }, format='multipart')
        self.assertEqual(resp.status_code, 403)

    def test_active_job_limit(self):
        for _ in range(3):
            self.assertEqual(self.start().status_code, 202)
        resp = self.start()
        self.assertEqual(resp.status_code, 400)

    def test_there_is_no_daily_limit(self):
        # 2026-11-23: egasi qarori — kunlik cheklov yo'q (avval 10 tadan keyin rad etilardi)
        for _ in range(12):
            self.assertEqual(self.start().status_code, 202)
            AiQuizJob.objects.update(status='done')

    # ── yurgizish ─────────────────────────────────────────────────────

    def test_full_flow_creates_a_draft_quiz_and_notifies(self):
        job_id = self.start().json()['id']
        self.sync()  # queued -> processing -> (status done) -> generating -> done, bir siklda
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'done', job.error)
        quiz = Quiz.objects.get(pk=job.quiz_id)
        self.assertEqual(quiz.status, Quiz.Status.PUBLISHED)  # guruh tanlangan: darhol e'lon qilinadi
        self.assertEqual(str(quiz.course_id), str(self.course_id))
        self.assertEqual(quiz.questions.count(), 2)
        self.assertEqual(sorted(quiz.questions.values_list('points', flat=True)), [1, 2])
        self.assertFalse(job.source_file)  # material o'chirilgan
        # Xizmatga to'g'ri chaqiriqlar
        self.assertEqual(self.fake.blueprint_payload['standard_version_id'], 'ver-1')  # eng yangi versiya
        self.assertNotIn('question_type', self.fake.blueprint_payload)
        self.assertEqual(self.fake.blueprint_payload['requested_total'], 10)
        self.assertEqual(self.fake.blueprint_payload['document_id'], 'doc-1')
        self.assertEqual(self.fake.upload_params['subject_id'], 'sub-math')
        note = Notification.objects.get(kind='ai_quiz_ready')
        self.assertEqual(note.link_id, str(quiz.id))

    def test_polling_waits_until_processing_is_done(self):
        self.fake.extraction = 'embedding'
        job_id = self.start().json()['id']
        self.sync()
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'processing')
        self.sync()
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'processing')
        self.assertEqual(self.fake.calls.count(('POST', '/documents')), 1)  # qayta yuklanmaydi
        self.fake.extraction = 'done'
        self.sync()
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'done')

    def test_generation_runs_in_the_background_and_is_polled(self):
        self.fake.test_state = 'generating'
        job_id = self.start().json()['id']
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual((job.status, job.attempts), ('generating', 0))
        self.assertEqual(job.plan['tc_test_id'], 'test-1')
        self.assertNotIn(('GET', '/tests/test-1/export'), self.fake.calls)
        self.sync()
        self.assertEqual(self.fake.calls.count(('POST', '/tests/generate')), 1)  # qayta boshlanmaydi
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).attempts, 0)  # kutish urinish hisoblanmaydi
        self.fake.test_state = 'ready'
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'done', job.error)
        self.assertEqual(self.fake.calls.count(('POST', '/tests/generate')), 1)

    def test_the_test_is_approved_in_the_service_before_it_is_exported(self):
        job_id = self.start().json()['id']
        self.sync()
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'done')
        calls = self.fake.calls
        self.assertLess(calls.index(('POST', '/tests/test-1/approve')), calls.index(('GET', '/tests/test-1/export')))

    def test_a_refused_approval_fails_the_job_instead_of_importing_an_unapproved_test(self):
        self.fake.approve_status = 409
        job_id = self.start().json()['id']
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertNotIn(('GET', '/tests/test-1/export'), self.fake.calls)

    def test_a_failed_generation_fails_the_job_with_the_services_reason(self):
        self.fake.test_state = 'failed'
        self.fake.test_error = "AI hisobida mablag' tugagan"
        job_id = self.start().json()['id']
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn("mablag' tugagan", job.error)
        self.assertTrue(Notification.objects.filter(kind='ai_quiz_failed').exists())

    def test_a_partial_test_is_accepted_and_the_teacher_is_told(self):
        self.fake.test_state = 'partial'
        job_id = self.start(question_count=30).json()['id']
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'done', job.error)
        self.assertIn('so\'ralgan 30 tadan kam', job.summary)

    def test_unknown_standard_is_a_permanent_failure(self):
        job_id = self.start(standard='sat').json()['id']  # soxta xizmatda DIGITAL_SAT versiyalari yo'q -> 404 emas, bo'sh emas
        with patch.dict('apps.quizzes.tc_client.STANDARD_CODES', {'sat': 'NO_SUCH'}):
            self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn('NO_SUCH', job.error)

    def test_closed_registration_explains_how_to_create_the_service_account(self):
        self.fake.registered = False
        self.fake.register_status = 403
        job_id = self.start().json()['id']
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn('create-user', job.error)

    def test_processing_failure_fails_the_job_with_reason(self):
        self.fake.extraction = 'failed'
        self.fake.extraction_error = 'skanerlangan PDF'
        job_id = self.start().json()['id']
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn('skanerlangan', job.error)
        self.assertTrue(Notification.objects.filter(kind='ai_quiz_failed').exists())
        self.assertFalse(job.source_file)

    def test_service_rejecting_generation_is_a_permanent_failure(self):
        self.fake.generate_status = 400
        job_id = self.start().json()['id']
        self.sync()
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'failed')

    def test_server_error_is_retried_after_a_pause(self):
        self.fake.generate_status = 503
        job_id = self.start().json()['id']
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual((job.status, job.attempts), ('generating', 1))
        self.fake.generate_status = 200
        self.sync()  # pauza tugamagan — xizmatga qayta murojaat qilinmaydi
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'generating')
        self.assertEqual(self.fake.calls.count(('POST', '/tests/generate')), 1)
        AiQuizJob.objects.filter(pk=job_id).update(updated_at=timezone.now() - timedelta(minutes=3))
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'done', job.error)
        self.assertEqual(Quiz.objects.filter(status='published').count(), 1)

    def test_repeated_generation_failures_stop_with_a_clear_message(self):
        self.fake.generate_status = 500
        job_id = self.start().json()['id']
        for _ in range(3):
            self.sync()
            AiQuizJob.objects.filter(pk=job_id).update(updated_at=timezone.now() - timedelta(minutes=3))
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertEqual(job.attempts, 3)
        self.assertIn('kunlik limit', job.error)
        self.assertEqual(self.fake.calls.count(('POST', '/tests/generate')), 3)
        self.assertTrue(Notification.objects.filter(kind='ai_quiz_failed').exists())

    def test_unreachable_service_waits_then_gives_up(self):
        job_id = self.start().json()['id']
        with patch('apps.quizzes.tc_client.requests.request', side_effect=requests.ConnectionError('down')):
            self.sync()
            self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'queued')
            AiQuizJob.objects.filter(pk=job_id).update(created_at=timezone.now() - timedelta(minutes=46))
            self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn('Vaqt tugadi', job.error)

    def test_a_busy_or_restarting_service_does_not_kill_the_job(self):
        """429 (navbat to'la) yoki qayta ishga tushayotganda proksi bergan HTML — vaqtinchalik: ish keyingi siklda davom etadi."""
        html = reply(200, {})
        html.json = lambda: json.loads('<html>')
        for broken in (reply(429, {'detail': 'busy'}), html, reply(200, {'kutilmagan': 1})):
            job_id = self.start().json()['id']
            tc_client._state['token'] = 'tok'
            with patch('apps.quizzes.tc_client.requests.request', return_value=broken):
                self.sync()
            job = AiQuizJob.objects.get(pk=job_id)
            self.assertEqual((job.status, job.error), ('queued', ''))
            job.delete()

    @override_settings(OPENAI_API_KEY='sk-test')
    def test_jobs_waiting_for_one_service_do_not_hold_up_the_other(self):
        from apps.quizzes import ai_jobs

        owner = User.objects.create_user(username='aq_owner', password='x', role='teacher')
        for _n in range(6):
            AiQuizJob.objects.create(teacher=owner, topic='Kutmoqda', standard='sat', question_count=5)
        plain = AiQuizJob.objects.create(teacher=owner, topic='Oddiy', question_count=5)
        for url in ('', 'http://tc-api:8000/api/v1'):  # tashqi xizmat o'chirilgan; ishlayapti, lekin band
            with override_settings(TEST_CREATOR_URL=url), patch.object(ai_jobs, '_advance') as advance:
                ai_jobs.sync_jobs()
            self.assertIn(plain, [call.args[0] for call in advance.call_args_list], url)

    def test_empty_export_fails_with_helpful_message(self):
        self.fake.export = json.dumps({'title': 'x', 'questions': []}).encode()
        job_id = self.start().json()['id']
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn('savol yaratilmadi', job.error)

    def test_garbage_export_fails(self):
        self.fake.export = b'<html>not json'
        job_id = self.start().json()['id']
        self.sync()
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'failed')

    def test_service_account_is_registered_on_first_login(self):
        self.fake.registered = False
        job_id = self.start().json()['id']
        self.sync()
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'done')
        self.assertIn(('POST', '/auth/register'), self.fake.calls)

    def test_expired_token_is_refreshed_once(self):
        tc_client._state['token'] = 'stale'
        original = self.fake.__call__
        seen = {'stale_used': False}

        def wrapper(method, url, **kwargs):
            if kwargs.get('headers', {}).get('Authorization') == 'Bearer stale':
                seen['stale_used'] = True
                return reply(401, {'detail': 'expired'})
            return original(method, url, **kwargs)

        with patch('apps.quizzes.tc_client.requests.request', side_effect=wrapper):
            job_id = self.start().json()['id']
            self.sync()
        self.assertTrue(seen['stale_used'])
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'done')

    def test_command_is_noop_when_disabled(self):
        self.start()
        with override_settings(TEST_CREATOR_URL=''):
            self.sync()
        self.assertEqual(AiQuizJob.objects.get().status, 'queued')
        self.assertEqual(self.fake.calls, [])

    # ── ko'rish ───────────────────────────────────────────────────────

    def test_teacher_sees_only_own_jobs(self):
        job_id = self.start().json()['id']
        self.auth(self.teacher_token)
        listing = self.client.get('/api/v1/quizzes/ai-generate/').json()
        self.assertEqual([j['id'] for j in listing], [job_id])
        self.assertEqual(self.client.get(f'/api/v1/quizzes/ai-generate/{job_id}/').status_code, 200)

        from apps.accounts.tests import login, register
        register(self.client, 't3', 'teacher')
        self.auth(login(self.client, 't3'))
        self.assertEqual(self.client.get('/api/v1/quizzes/ai-generate/').json(), [])
        self.assertEqual(self.client.get(f'/api/v1/quizzes/ai-generate/{job_id}/').status_code, 404)

    def test_finished_job_exposes_the_draft_quiz_id(self):
        job_id = self.start().json()['id']
        self.sync()
        self.auth(self.teacher_token)
        body = self.client.get(f'/api/v1/quizzes/ai-generate/{job_id}/').json()
        self.assertEqual(body['status'], 'done')
        quiz = self.client.get(f"/api/v1/quizzes/{body['quiz']}/").json()
        self.assertEqual(quiz['status'], 'published')

    # ── qotib qolgan ishlar ───────────────────────────────────────────

    def test_a_job_stuck_in_processing_is_closed_with_a_reason(self):
        self.fake.extraction = 'embedding'  # xizmat hech qachon "done" demaydi
        job_id = self.start().json()['id']
        self.sync()
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'processing')
        self.sync()  # yangi ish — hali kutiladi
        self.assertEqual(AiQuizJob.objects.get(pk=job_id).status, 'processing')
        AiQuizJob.objects.filter(pk=job_id).update(updated_at=timezone.now() - timedelta(minutes=16))
        self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn('Material tahlili tugamadi', job.error)
        self.assertTrue(Notification.objects.filter(kind='ai_quiz_failed').exists())

    def test_old_jobs_expire_even_when_the_service_is_switched_off(self):
        job_id = self.start().json()['id']
        AiQuizJob.objects.filter(pk=job_id).update(created_at=timezone.now() - timedelta(minutes=50))
        with override_settings(TEST_CREATOR_URL=''):
            self.sync()
        job = AiQuizJob.objects.get(pk=job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn('Vaqt tugadi', job.error)
