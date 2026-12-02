"""Import qilingan test DARHOL DB'ga doimiy (draft) yoziladi; e'lon qilinguncha
o'quvchiga ko'rinmaydi; to'liq bo'lgach `publish` bilan e'lon qilinadi."""
from unittest.mock import Mock, patch

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.notifications.models import Notification

from .models import Question, Quiz
from .tests import _build_docx
from .tests_google_forms_scrape import FORM_URL, REAL_FORM_HTML
from .tests_question_types import QuizTestBase

DOCX_LINES = [
    'Fizika testi',
    '1. Yorug\'lik tezligi?', 'A) 300 000', 'B) 150 000', "To'g'ri javob: A",
    '2. Javobi yozilmagan savol?', 'A) x', 'B) y',
]


def _forms_response():
    resp = Mock()
    resp.status_code = 200
    resp.text = REAL_FORM_HTML
    resp.content = REAL_FORM_HTML.encode('utf-8')
    return resp


class ImportSavesDraftTests(QuizTestBase):
    def import_docx(self, **extra):
        self.auth(self.teacher_token)
        upload = SimpleUploadedFile('t.docx', _build_docx(DOCX_LINES))
        return self.client.post(
            '/api/v1/quizzes/import/', {'file': upload, **extra}, format='multipart',
        )

    def test_import_without_topic_is_still_a_non_persisting_preview(self):
        resp = self.import_docx()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Quiz.objects.count(), 0)

    def test_import_with_topic_persists_draft_immediately(self):
        resp = self.import_docx(topic='Yorug\'lik', course=self.course_id)
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        self.assertEqual(body['status'], 'draft')
        self.assertEqual(len(body['questions']), 2)
        self.assertEqual([w['question_number'] for w in body['warnings']], [2])
        quiz = Quiz.objects.get(pk=body['id'])
        self.assertEqual(quiz.status, 'draft')
        self.assertEqual(Question.objects.filter(quiz=quiz).count(), 2)
        # javobi yozilmagan savol ham saqlangan (to'g'ri variant yo'q)
        second = quiz.questions.get(order=1)
        self.assertEqual(second.options.filter(is_correct=True).count(), 0)

    def test_import_with_a_topic_only_saves_an_ungrouped_draft(self):
        resp = self.import_docx(topic='x')  # guruh ham, fan ham majburiy emas (2026-11-10)
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertIsNone(resp.json()['course'])

    def test_google_form_import_saves_ungrouped_draft_by_subject(self):
        self.auth(self.teacher_token)
        with patch('apps.quizzes.google_forms_scrape.requests.get', return_value=_forms_response()):
            resp = self.client.post('/api/v1/quizzes/import-google-form/', {
                'url': FORM_URL, 'topic': 'Kvant', 'subject': 'physics',
            }, format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        self.assertEqual(body['status'], 'draft')
        self.assertIsNone(body['course'])
        self.assertEqual(body['subject'], 'physics')
        self.assertEqual(len(body['questions']), 2)


class DraftVisibilityAndPublishTests(QuizTestBase):
    SINGLE_NO_ANSWER = [{'type': 'single', 'text': 'Q1', 'options': [{'text': 'a'}, {'text': 'b'}]}]

    def make_draft(self, questions=None):
        self.auth(self.teacher_token)
        return self.client.post('/api/v1/quizzes/', {
            'course': self.course_id, 'topic': 'Mavzu', 'status': 'draft',
            'questions': questions or self.SINGLE_NO_ANSWER,
        }, format='json')

    def test_draft_allows_questions_without_correct_answer_but_published_does_not(self):
        self.assertEqual(self.make_draft().status_code, 201)
        self.auth(self.teacher_token)
        strict = self.client.post('/api/v1/quizzes/', {
            'course': self.course_id, 'topic': 'Mavzu', 'questions': self.SINGLE_NO_ANSWER,
        }, format='json')
        self.assertEqual(strict.status_code, 400)

    def test_empty_draft_is_allowed_but_empty_published_quiz_and_publishing_it_are_not(self):
        """"Yangi test" > "Davom etish" savolsiz qoralama yaratadi; savollar keyingi qadamda qo'shiladi."""
        self.auth(self.teacher_token)
        resp = self.client.post('/api/v1/quizzes/', {
            'course': self.course_id, 'topic': 'Bo\'sh', 'title': 'Bo\'sh', 'status': 'draft', 'questions': []}, format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        quiz_id = resp.json()['id']
        self.assertEqual((resp.json()['status'], resp.json()['questions']), ('draft', []))
        # e'lon qilinadigan testda savol shart (avvalgidek)
        strict = self.client.post('/api/v1/quizzes/', {'course': self.course_id, 'topic': 'X', 'questions': []}, format='json')
        self.assertEqual(strict.status_code, 400)
        # savolsiz qoralamani e'lon qilib bo'lmaydi
        self.assertEqual(self.client.post(f'/api/v1/quizzes/{quiz_id}/publish/').status_code, 400)
        # o'quvchiga ko'rinmaydi
        self.auth(self.child_token)
        self.assertEqual(self.client.get(f'/api/v1/quizzes/{quiz_id}/').status_code, 404)
        # savol qo'shilgach e'lon qilinadi
        self.auth(self.teacher_token)
        complete = [{'type': 'single', 'text': 'Q1', 'options': [{'text': 'a', 'is_correct': True}, {'text': 'b'}]}]
        patched = self.client.patch(f'/api/v1/quizzes/{quiz_id}/', {'questions': complete, 'status': 'draft'}, format='json')
        self.assertEqual(patched.status_code, 200, patched.content)
        self.assertEqual(self.client.post(f'/api/v1/quizzes/{quiz_id}/publish/').status_code, 200)

    def test_draft_hidden_from_students_and_sends_no_notification(self):
        quiz_id = self.make_draft().json()['id']
        self.auth(self.child_token)
        self.assertEqual(self.client.get(f'/api/v1/quizzes/{quiz_id}/').status_code, 404)
        listing = self.client.get('/api/v1/quizzes/').json()
        rows = listing['results'] if isinstance(listing, dict) else listing
        self.assertEqual(rows, [])
        self.assertFalse(Notification.objects.filter(link_type='quiz').exists())
        # o'qituvchi ko'radi
        self.auth(self.teacher_token)
        self.assertEqual(self.client.get(f'/api/v1/quizzes/{quiz_id}/').status_code, 200)

    def test_publish_rejected_until_every_question_has_a_correct_answer(self):
        quiz_id = self.make_draft().json()['id']
        self.auth(self.teacher_token)
        resp = self.client.post(f'/api/v1/quizzes/{quiz_id}/publish/')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('1', str(resp.json()['error']['details']['questions']))
        self.assertEqual(Quiz.objects.get(pk=quiz_id).status, 'draft')

    COMPLETE = [{'type': 'single', 'text': 'Q1', 'options': [{'text': 'a', 'is_correct': True}, {'text': 'b'}]}]

    def test_saving_incomplete_draft_keeps_it_a_draft(self):
        quiz_id = self.make_draft().json()['id']
        self.auth(self.teacher_token)
        resp = self.client.patch(f'/api/v1/quizzes/{quiz_id}/', {'questions': self.SINGLE_NO_ANSWER}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()['status'], 'draft')

    def test_saving_a_complete_draft_auto_publishes_it_and_notifies(self):
        quiz_id = self.make_draft().json()['id']
        self.auth(self.teacher_token)
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.patch(f'/api/v1/quizzes/{quiz_id}/', {'questions': self.COMPLETE}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()['status'], 'published')
        self.assertTrue(Notification.objects.filter(link_type='quiz').exists())
        self.auth(self.child_token)
        self.assertEqual(self.client.get(f'/api/v1/quizzes/{quiz_id}/').status_code, 200)

    def test_metadata_only_save_of_already_complete_draft_publishes_too(self):
        self.auth(self.teacher_token)
        quiz_id = self.client.post('/api/v1/quizzes/', {
            'course': self.course_id, 'topic': 'M', 'status': 'draft', 'questions': self.COMPLETE,
        }, format='json').json()['id']
        resp = self.client.patch(f'/api/v1/quizzes/{quiz_id}/', {'title': 'Yangi nom'}, format='json')
        self.assertEqual(resp.json()['status'], 'published')

    def test_status_draft_keeps_a_complete_quiz_as_draft(self):
        quiz_id = self.make_draft().json()['id']
        self.auth(self.teacher_token)
        resp = self.client.patch(
            f'/api/v1/quizzes/{quiz_id}/', {'questions': self.COMPLETE, 'status': 'draft'}, format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()['status'], 'draft')

    def test_explicit_status_published_on_incomplete_draft_is_400(self):
        quiz_id = self.make_draft().json()['id']
        self.auth(self.teacher_token)
        resp = self.client.patch(f'/api/v1/quizzes/{quiz_id}/', {'status': 'published'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Quiz.objects.get(pk=quiz_id).status, 'draft')

    def test_published_quiz_cannot_be_moved_back_to_draft(self):
        self.auth(self.teacher_token)
        quiz_id = self.client.post('/api/v1/quizzes/', {
            'course': self.course_id, 'topic': 'M', 'questions': self.COMPLETE,
        }, format='json').json()['id']
        resp = self.client.patch(f'/api/v1/quizzes/{quiz_id}/', {'status': 'draft'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_published_quiz_edit_still_requires_correct_answers(self):
        self.auth(self.teacher_token)
        quiz_id = self.client.post('/api/v1/quizzes/', {
            'course': self.course_id, 'topic': 'Mavzu', 'questions': [
                {'type': 'single', 'text': 'Q', 'options': [{'text': 'a', 'is_correct': True}, {'text': 'b'}]},
            ],
        }, format='json').json()['id']
        resp = self.client.patch(f'/api/v1/quizzes/{quiz_id}/', {'questions': self.SINGLE_NO_ANSWER}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_publishing_an_already_published_quiz_is_a_no_op(self):
        self.auth(self.teacher_token)
        published_id = self.client.post('/api/v1/quizzes/', {
            'course': self.course_id, 'topic': 'M', 'questions': [
                {'type': 'single', 'text': 'Q', 'options': [{'text': 'a', 'is_correct': True}, {'text': 'b'}]},
            ],
        }, format='json').json()['id']
        resp = self.client.post(f'/api/v1/quizzes/{published_id}/publish/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'published')

    def test_student_cannot_publish(self):
        quiz_id = self.make_draft().json()['id']
        self.auth(self.child_token)
        self.assertEqual(self.client.post(f'/api/v1/quizzes/{quiz_id}/publish/').status_code, 403)
