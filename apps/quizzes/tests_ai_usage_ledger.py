"""AI sarfi jurnali va o'qituvchining oylik chegarasi (2026-12-01)."""
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User

from . import ai_usage, llm
from .models import AiUsage


def _response(prompt=1000, completion=500, content='{"ok": true}'):
    response = mock.Mock(status_code=200)
    response.json.return_value = {
        'choices': [{'message': {'content': content}, 'finish_reason': 'stop'}],
        'usage': {'prompt_tokens': prompt, 'completion_tokens': completion, 'total_tokens': prompt + completion},
    }
    return response


@override_settings(OPENAI_API_KEY='k', OPENAI_MODEL='gpt-4o-mini', AI_TEACHER_MONTHLY_USD_CAP=1.0)
class AiUsageTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='au_t', password='x', role='teacher')
        self.student = User.objects.create_user(username='au_s', password='x', role='student')

    def test_prices_prefix_match_and_unknown_model_is_conservative(self):
        self.assertEqual(ai_usage.price_for('gpt-4o-mini-2024-07-18'), (0.15, 0.60))
        self.assertEqual(ai_usage.price_for('gpt-4o-2024-08-06'), (2.50, 10.00))
        self.assertEqual(ai_usage.price_for('gpt-4.1-mini'), (0.40, 1.60))
        self.assertEqual(ai_usage.price_for('brand-new-model'), ai_usage.UNKNOWN_MODEL_PRICE)
        # 1000 kirish + 500 chiqish gpt-4o-mini: 0.00015 + 0.0003
        self.assertEqual(ai_usage.cost_usd('gpt-4o-mini', 1000, 500), Decimal('0.000450'))

    @override_settings(AI_PRICES={'gpt-4o-mini': [1.0, 2.0]})
    def test_prices_can_be_overridden_in_settings(self):
        self.assertEqual(ai_usage.cost_usd('gpt-4o-mini', 1_000_000, 1_000_000), Decimal('3.000000'))

    def test_chat_call_is_recorded_for_the_scope_user(self):
        with mock.patch('apps.quizzes.llm.requests.post', return_value=_response()):
            with ai_usage.usage_scope(self.teacher, 'quiz', 'job-1'):
                llm.chat_json('s', 'u')
        row = AiUsage.objects.get()
        self.assertEqual((row.user, row.feature, row.model, row.ref), (self.teacher, 'quiz', 'gpt-4o-mini', 'job-1'))
        self.assertEqual((row.prompt_tokens, row.completion_tokens, row.total_tokens), (1000, 500, 1500))
        self.assertEqual(row.cost_usd, Decimal('0.000450'))

    def test_call_outside_any_scope_is_still_logged_without_user(self):
        with mock.patch('apps.quizzes.llm.requests.post', return_value=_response()):
            llm.chat_json('s', 'u')
        row = AiUsage.objects.get()
        self.assertEqual((row.user, row.feature), (None, 'other'))

    def test_retry_inside_one_call_is_billed_twice(self):
        bad = _response(content='not json')
        with mock.patch('apps.quizzes.llm.requests.post', side_effect=[bad, _response()]):
            llm.chat_json('s', 'u')
        self.assertEqual(AiUsage.objects.count(), 2)  # noto'g'ri JSON uchun qayta so'rov ham pullik

    def test_monthly_cap_blocks_next_call_without_touching_the_network(self):
        AiUsage.objects.create(user=self.teacher, feature='quiz', model='gpt-4o', cost_usd=Decimal('1.000000'))
        with mock.patch('apps.quizzes.llm.requests.post') as post:
            with ai_usage.usage_scope(self.teacher, 'quiz', 'j'):
                with self.assertRaises(llm.LLMError) as ctx:
                    llm.chat_json('s', 'u')
        post.assert_not_called()
        self.assertTrue(ctx.exception.permanent)
        self.assertIn('Oylik AI limiti tugadi', str(ctx.exception))

    def test_under_the_cap_calls_pass(self):
        AiUsage.objects.create(user=self.teacher, feature='quiz', model='gpt-4o', cost_usd=Decimal('0.990000'))
        with mock.patch('apps.quizzes.llm.requests.post', return_value=_response()):
            with ai_usage.usage_scope(self.teacher, 'homework', 'x'):
                self.assertEqual(llm.chat_json('s', 'u'), {'ok': True})

    def test_cap_counts_only_this_month_and_only_this_teacher(self):
        last_month = AiUsage.objects.create(user=self.teacher, feature='quiz', model='gpt-4o', cost_usd=Decimal('50'))
        AiUsage.objects.filter(pk=last_month.pk).update(created_at=ai_usage.month_start() - timedelta(days=2))
        other = User.objects.create_user(username='au_o', password='x', role='teacher')
        AiUsage.objects.create(user=other, feature='quiz', model='gpt-4o', cost_usd=Decimal('50'))
        with mock.patch('apps.quizzes.llm.requests.post', return_value=_response()):
            with ai_usage.usage_scope(self.teacher, 'quiz', 'j'):
                self.assertEqual(llm.chat_json('s', 'u'), {'ok': True})

    def test_student_ai_is_logged_but_not_capped(self):
        AiUsage.objects.create(user=self.student, feature='student', model='gpt-4o', cost_usd=Decimal('99'))
        with mock.patch('apps.quizzes.llm.requests.post', return_value=_response()):
            with ai_usage.usage_scope(self.student, 'student'):
                llm.chat_json('s', 'u')
        self.assertEqual(AiUsage.objects.filter(user=self.student).count(), 2)

    @override_settings(AI_TEACHER_MONTHLY_USD_CAP=0)
    def test_zero_cap_disables_the_limit(self):
        AiUsage.objects.create(user=self.teacher, feature='quiz', model='gpt-4o', cost_usd=Decimal('999'))
        with mock.patch('apps.quizzes.llm.requests.post', return_value=_response()):
            with ai_usage.usage_scope(self.teacher, 'quiz', 'j'):
                self.assertEqual(llm.chat_json('s', 'u'), {'ok': True})

    def test_failed_ledger_write_never_breaks_the_ai_call(self):
        with mock.patch('apps.quizzes.llm.requests.post', return_value=_response()), \
                mock.patch.object(AiUsage.objects, 'create', side_effect=RuntimeError('db down')):
            self.assertEqual(llm.chat_json('s', 'u'), {'ok': True})

    def test_speech_and_transcription_have_flat_costs(self):
        speech = mock.Mock(status_code=200, content=b'mp3')
        with mock.patch('apps.quizzes.llm.requests.post', return_value=speech), override_settings(OPENAI_TTS_MODEL='tts-1'):
            with ai_usage.usage_scope(self.teacher, 'quiz', 'j'):
                llm.speech('x' * 1000, 'alloy')
        stt = mock.Mock(status_code=200)
        stt.json.return_value = {'text': 'salom', 'duration': 120.0}
        with mock.patch('apps.quizzes.llm.requests.post', return_value=stt):
            with ai_usage.usage_scope(self.teacher, 'homework', 'j'):
                llm.transcribe(b'a', 'a.m4a')
        costs = sorted(AiUsage.objects.values_list('cost_usd', flat=True))
        self.assertEqual(costs, [Decimal('0.012000'), Decimal('0.015000')])  # 120 s * 0.006/min = 0.012; 1000 belgi * 15/1M = 0.015

    def test_admin_changelist_shows_monthly_table(self):
        admin = User.objects.create_superuser(username='au_admin', password='x', email='a@a.uz')
        AiUsage.objects.create(user=self.teacher, feature='quiz', model='gpt-4o-mini', total_tokens=1500, cost_usd=Decimal('0.00045'))
        self.client.force_login(admin)
        response = self.client.get('/admin/quizzes/aiusage/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Shu oy AI sarfi')
        self.assertContains(response, 'au_t')
