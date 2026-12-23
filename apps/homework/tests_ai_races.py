"""AI tekshiruvi fon ishi: parallel amallar (o'qituvchi tasdiqlaydi, tugma qayta bosiladi) va bitta buzuq javob
natijani buzmasin, navbatni to'xtatmasin."""
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from . import ai_client, services
from .models import Submission
from .tests_ai_service import AI_ON, AI_RESULT
from . import tests_hardening

SUBMIT, FETCH = 'apps.homework.ai_client.submit', 'apps.homework.ai_client.fetch'
READY = {'status': 'pending_review', 'ai_result': AI_RESULT}


@override_settings(**AI_ON)
class AiRaceTests(tests_hardening.TestCase):
    setUp, api = tests_hardening.HomeworkBase.setUp, tests_hardening.HomeworkBase.api
    assignment, submit, review = (tests_hardening.HomeworkBase.assignment, tests_hardening.HomeworkBase.submit,
                                  tests_hardening.HomeworkBase.review)

    def checking(self, external_id='ext-1'):
        with patch(SUBMIT, return_value=external_id):
            response = self.submit(self.assignment(ai_check=True))
        submission = Submission.objects.get(pk=response.data['id'])  # o'quvchiga `checking` ko'rsatilmaydi
        self.assertEqual(submission.status, Submission.Status.CHECKING)
        return submission

    def manual(self):
        with patch(SUBMIT, side_effect=ai_client.AIServiceError('x')):
            response = self.submit(self.assignment(ai_check=True))
        return Submission.objects.get(pk=response.data['id'])

    def recheck(self, submission):
        return self.api(self.teacher).post(f'/api/v1/homework/submissions/{submission.pk}/recheck/')

    def test_recheck_of_an_old_submission_gets_the_full_waiting_time(self):
        submission = self.manual()
        Submission.objects.filter(pk=submission.pk).update(updated_at=timezone.now() - timedelta(days=2))
        with patch(SUBMIT, return_value='ext-2'):
            self.assertEqual(self.recheck(submission).status_code, 200)
        with patch(FETCH, return_value={'status': 'processing'}):
            self.assertEqual(services.sync_ai_results()['waiting'], 1)
        submission.refresh_from_db()
        self.assertEqual(submission.status, Submission.Status.CHECKING)

    def test_a_grade_given_while_sending_is_not_overwritten(self):
        submission = self.manual()

        def teacher_grades_meanwhile(*args, **kwargs):
            self.assertEqual(self.review(submission.pk, {'grade_value': 5}).status_code, 200)
            return 'ext-2'

        with patch(SUBMIT, side_effect=teacher_grades_meanwhile):
            self.recheck(submission)
        submission.refresh_from_db()
        self.assertEqual((submission.status, submission.grade_value), (Submission.Status.DONE, 5))

    def test_pressing_recheck_twice_sends_one_paid_check(self):
        submission = self.manual()
        second = []

        def press_again(*args, **kwargs):
            if not second:
                second.append(None)
                second[0] = self.recheck(submission).status_code
            return 'ext-2'

        with patch(SUBMIT, side_effect=press_again) as send:
            self.assertEqual(self.recheck(submission).status_code, 200)
        self.assertEqual((second, send.call_count), ([400], 1))

    def test_two_scheduler_runs_apply_one_result_once(self):
        self.checking()
        inner = []

        def another_run_meanwhile(external_id):
            if not inner:
                inner.append(None)
                inner[0] = services.sync_ai_results()['done']
            return READY

        with patch(FETCH, side_effect=another_run_meanwhile), \
                patch('apps.homework.services._notify_new_submission') as notify:
            outer = services.sync_ai_results()['done']
        self.assertEqual((inner, outer, notify.call_count), ([1], 0, 1))

    def test_one_broken_answer_does_not_stop_the_queue(self):
        broken, good = self.checking('ext-bad'), self.checking('ext-good')
        with patch(FETCH, side_effect=lambda external_id: ['nonsense'] if external_id == 'ext-bad' else READY):
            result = services.sync_ai_results()
        good.refresh_from_db()
        broken.refresh_from_db()
        self.assertEqual((good.status, broken.status), (Submission.Status.PENDING_REVIEW, Submission.Status.CHECKING))
        self.assertEqual(result['done'], 1)

    def test_control_characters_from_the_model_are_not_stored(self):
        submission = self.checking()
        answer = {'status': 'pending_review', 'ai_result': {'overall_score': 50, 'summary': 'a\x00b\x0bc\ud800'}}
        with patch(FETCH, return_value=answer):
            services.sync_ai_results()
        submission.refresh_from_db()
        self.assertEqual(submission.result['summary'], 'ab c')  # NUL va yarim emoji yo'q, varaq uzilishi probel bo'ldi
