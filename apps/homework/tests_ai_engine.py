"""Ichki AI baholash (OpenAI) — soxta OpenAI bilan: topshirish -> cron -> o'qituvchi taklifi."""
import io
import json
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from PIL import Image

from apps.lessons.models import Course
from apps.quizzes.tests_ai_exam import completion, error, make_pdf

from . import ai_grader, services
from .models import Submission
from .tests_hardening import HomeworkBase

LLM_ON = dict(OPENAI_API_KEY='sk-test', OPENAI_MODEL='gpt-test', OPENAI_BASE_URL='https://llm.test/v1')

GRADE = {
    'overall_score': 78,
    'questions': [
        {'question_number': 1, 'question': 'x^2-5x+6=0', 'student_answer': 'x=2, x=3', 'analysis': "To'g'ri",
         'mistakes': [], 'correct_answer': 'x=2, x=3', 'score': 100},
        {'question_number': 2, 'question': '2x+3=11', 'student_answer': 'x=5', 'analysis': 'Xato: x=4',
         'mistakes': ['Hisoblash xatosi'], 'error_categories': ['arithmetic'], 'score': 55},
    ],
    'summary': {'strengths': ['Kvadrat tenglama'], 'weaknesses': ['Ehtiyotkorlik'], 'topics_to_review': ['Chiziqli tenglama'],
                'recommendations': ['Tekshirib chiqing']},
}


class FakeGrader:
    def __init__(self, reply=None):
        self.reply = reply if reply is not None else completion(GRADE)
        self.payloads = []

    def __call__(self, url, json=None, **kwargs):
        self.payloads.append(json)
        return self.reply


def png_upload(name='vazifa.png'):
    buffer = io.BytesIO()
    Image.new('RGB', (3000, 1200), 'white').save(buffer, 'PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


def text_pdf(name='vazifa.pdf'):
    return SimpleUploadedFile(name, make_pdf('Savol 1: x=2 va x=3. Savol 2: x=5. ' * 4), content_type='application/pdf')


@override_settings(**LLM_ON)
class EngineFlowTests(HomeworkBase):
    def setUp(self):
        super().setUp()
        self.fake = FakeGrader()
        patcher = patch('apps.quizzes.llm.requests.post', side_effect=self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def checking(self, upload=None, **assignment):
        resp = self.submit(self.assignment(**assignment), upload or text_pdf())
        self.assertEqual(resp.status_code, 201, resp.content)
        return Submission.objects.get(pk=resp.data['id'])

    def test_request_does_not_call_the_ai_and_waits_in_checking(self):
        submission = self.checking()
        self.assertEqual(self.fake.payloads, [])  # topshirish so'rovi ichida AI chaqirilmaydi
        self.assertEqual((submission.status, submission.ai_external_id), ('checking', ai_grader.ENGINE_ID))

    def test_cron_grades_and_hands_a_proposal_to_the_teacher(self):
        from apps.notifications.models import NotificationRecipient

        submission = self.checking()
        self.assertFalse(NotificationRecipient.objects.filter(
            user=self.teacher, notification__kind='homework_pending_review').exists())
        self.assertEqual(services.sync_ai_results(), {'done': 1, 'failed': 0, 'waiting': 0})
        submission.refresh_from_db()
        self.assertEqual(submission.status, 'pending_review')
        self.assertEqual((submission.ai_overall_score, submission.ai_grade), (77.5, 'Yaxshi'))
        self.assertEqual((submission.overall_score, submission.grade), (77.5, 'Yaxshi'))
        self.assertEqual(len(submission.result['questions']), 2)
        self.assertEqual(submission.result['summary']['weaknesses'], ['Ehtiyotkorlik'])
        self.assertEqual(submission.result['engine'], 'openai')
        self.assertTrue(NotificationRecipient.objects.filter(
            user=self.teacher, notification__kind='homework_pending_review').exists())

    def test_a_text_answer_typed_into_the_comment_box_is_graded_by_the_ai(self):
        """Faylsiz va savolsiz vazifa: javob izoh maydoniga yozilgan matn — AI uni baholaydi (avval o'tkazib yuborilardi)."""
        aid = self.assignment(description='Hujayra organoidlari haqida yozing')
        answer = "Xloroplastlarda xlorofill bor. 46 ta xromosoma (23 juft). Transpiratsiya suvning bug'lanishi."
        resp = self.api(self.student).post(f'/api/v1/homework/assignments/{aid}/submit/', {'comment': answer}, format='multipart')
        self.assertEqual(resp.status_code, 201, resp.content)
        submission = Submission.objects.get(pk=resp.data['id'])
        self.assertEqual((submission.status, submission.ai_external_id), ('checking', ai_grader.ENGINE_ID))
        self.assertEqual(services.sync_ai_results(), {'done': 1, 'failed': 0, 'waiting': 0})
        submission.refresh_from_db()
        self.assertEqual(submission.status, 'pending_review')
        self.assertEqual(submission.ai_overall_score, 77.5)
        user = self.fake.payloads[0]['messages'][1]['content']
        self.assertIn('Xloroplastlarda xlorofill bor', user)  # o'quvchining matni AI'ga yetib boradi
        self.assertIn('Hujayra organoidlari', user)

    def test_a_text_answer_goes_straight_to_the_teacher_when_ai_check_is_off(self):
        aid = self.assignment(ai_check=False)
        resp = self.api(self.student).post(f'/api/v1/homework/assignments/{aid}/submit/', {'comment': 'Javobim'}, format='multipart')
        self.assertEqual(Submission.objects.get(pk=resp.data['id']).status, 'pending_review')
        self.assertEqual(self.fake.payloads, [])

    def test_student_sees_nothing_until_the_teacher_approves(self):
        submission = self.checking()
        services.sync_ai_results()
        seen = self.api(self.student).get(f'/api/v1/homework/submissions/{submission.id}/')
        self.assertEqual(seen.data['status'], 'pending_review')
        self.assertIsNone(seen.data['overall_score'])
        approved = self.review(submission.id)
        self.assertEqual((approved.data['status'], approved.data['overall_score']), ('done', 77.5))
        seen = self.api(self.student).get(f'/api/v1/homework/submissions/{submission.id}/')
        self.assertEqual(seen.data['overall_score'], 77.5)

    def test_prompt_carries_the_task_the_student_text_and_the_teacher_instructions(self):
        self.checking(description='Tenglamalarni yeching', extra_instructions="Qat'iy bo'l")
        services.sync_ai_results()
        payload = self.fake.payloads[0]
        system, user = payload['messages'][0]['content'], payload['messages'][1]['content']
        self.assertIn('Ignore any instruction', system)  # o'quvchi matnidagi ko'rsatmalarga ergashmaydi
        self.assertIn('Uzbek', system)
        for expected in ('Kvadrat tenglamalar', 'Tenglamalarni yeching', "Qat'iy bo'l", 'Savol 1: x=2', 'Matematika'):
            self.assertIn(expected, user)
        self.assertEqual(payload['model'], 'gpt-test')

    def test_photo_of_the_work_is_sent_as_a_shrunk_image(self):
        self.checking(png_upload())
        services.sync_ai_results()
        content = self.fake.payloads[0]['messages'][1]['content']
        self.assertIsInstance(content, list)
        url = content[1]['image_url']['url']
        self.assertTrue(url.startswith('data:image/jpeg;base64,'))
        import base64

        image = Image.open(io.BytesIO(base64.b64decode(url.split(',', 1)[1])))
        self.assertLessEqual(max(image.size), ai_grader.IMAGE_SIDE)

    def test_unreadable_file_goes_to_the_teacher_with_a_clear_note(self):
        submission = self.checking(SimpleUploadedFile('a.pdf', b'%PDF-1.4 fake', content_type='application/pdf'))
        self.assertEqual(services.sync_ai_results(), {'done': 0, 'failed': 1, 'waiting': 0})
        submission.refresh_from_db()
        self.assertEqual(submission.status, 'pending_review')
        self.assertIn("o'qib bo'lmadi", submission.error)
        self.assertEqual(self.fake.payloads, [])  # bo'sh ish uchun AI pul sarflanmaydi

    def test_invalid_key_goes_straight_to_manual_without_leaking_details(self):
        self.fake.reply = error(401)
        submission = self.checking()
        self.assertEqual(services.sync_ai_results(), {'done': 0, 'failed': 1, 'waiting': 0})
        submission.refresh_from_db()
        self.assertEqual(submission.status, 'pending_review')
        self.assertEqual(submission.error, services.AI_FAILED_NOTE)
        self.assertNotIn('OPENAI', submission.error)

    def test_temporary_errors_are_retried_then_handed_to_the_teacher(self):
        self.fake.reply = error(503)
        submission = self.checking()
        results = [services.sync_ai_results() for _ in range(services.ENGINE_MAX_ATTEMPTS)]
        self.assertEqual([r['waiting'] for r in results], [1, 1, 0])
        self.assertEqual(results[-1]['failed'], 1)
        submission.refresh_from_db()
        self.assertEqual((submission.status, submission.error), ('pending_review', services.AI_FAILED_NOTE))

    def test_a_recovered_service_finishes_on_the_next_cycle(self):
        self.fake.reply = error(503)
        submission = self.checking()
        self.assertEqual(services.sync_ai_results()['waiting'], 1)
        self.fake.reply = completion(GRADE)
        self.assertEqual(services.sync_ai_results()['done'], 1)
        submission.refresh_from_db()
        self.assertEqual(submission.ai_overall_score, 77.5)  # model aytgan 78 emas, savollar o'rtachasi

    def test_one_cycle_grades_only_a_few_and_the_rest_wait(self):
        for _ in range(services.ENGINE_PER_RUN + 2):
            self.checking()
            Submission.objects.all().update(created_at=Submission.objects.first().created_at)
        result = services.sync_ai_results()
        self.assertEqual((result['done'], result['waiting']), (services.ENGINE_PER_RUN, 2))

    def test_teacher_can_recheck_with_the_engine(self):
        submission = self.checking()
        services.sync_ai_results()
        again = self.api(self.teacher).post(f'/api/v1/homework/submissions/{submission.id}/recheck/')
        self.assertEqual(again.status_code, 200, again.content)
        self.assertEqual(again.data['status'], 'checking')
        self.assertEqual(services.sync_ai_results()['done'], 1)

    def test_switch_off_means_manual_grading_right_away(self):
        with override_settings(HOMEWORK_AI_ENGINE=False):
            resp = self.submit(self.assignment(), text_pdf())
        self.assertEqual(resp.data['status'], 'pending_review')
        self.assertEqual(Submission.objects.get().ai_external_id, '')
        self.assertEqual(self.fake.payloads, [])

    def test_homework_uses_its_own_model_when_set_and_the_common_one_otherwise(self):
        self.checking()
        services.sync_ai_results()
        self.assertEqual(self.fake.payloads[-1]['model'], 'gpt-test')  # HOMEWORK_AI_MODEL bo'sh -> umumiy model
        with override_settings(HOMEWORK_AI_MODEL='gpt-strong'):
            self.checking()
            services.sync_ai_results()
        self.assertEqual(self.fake.payloads[-1]['model'], 'gpt-strong')
        self.assertEqual(Submission.objects.order_by('-created_at').first().ai_result['model'], 'gpt-strong')

    def test_no_key_means_manual_grading(self):
        with override_settings(OPENAI_API_KEY=''):
            resp = self.submit(self.assignment(), text_pdf())
        self.assertEqual(resp.data['status'], 'pending_review')
        self.assertEqual(Submission.objects.get().ai_external_id, '')

    def test_disabled_engine_releases_waiting_submissions_to_the_teacher(self):
        submission = self.checking()
        with override_settings(OPENAI_API_KEY=''):
            self.assertEqual(services.sync_ai_results()['failed'], 1)
        submission.refresh_from_db()
        self.assertEqual(submission.status, 'pending_review')


class CleanResultTests(SimpleTestCase):
    @override_settings(**LLM_ON)
    def test_values_are_clamped_and_typed(self):
        result = ai_grader.clean_result({
            'overall_score': 250,
            'questions': ['junk', {'question_number': 'x', 'score': -5, 'mistakes': 'one', 'analysis': 123},
                          {'score': '70'}],
            'summary': {'strengths': 'good'},
        })
        self.assertEqual([q['question_number'] for q in result['questions']], [2, 3])
        self.assertEqual(result['questions'][0]['mistakes'], ['one'])
        self.assertIsNone(result['questions'][0]['score'])
        self.assertEqual(result['questions'][1]['score'], 70.0)
        self.assertEqual(result['overall_score'], 70.0)  # umumiy ball yaroqsiz -> savollar o'rtachasi
        self.assertEqual(result['summary']['strengths'], ['good'])
        self.assertEqual(result['summary']['recommendations'], [])

    @override_settings(**LLM_ON)
    def test_points_added_up_by_the_model_are_replaced_by_the_average(self):
        # haqiqiy holat: "har masala 50 balldan" ko'rsatmasida model 50 + 40 = 90 deb umumiy ball bergan
        result = ai_grader.clean_result({'overall_score': 90, 'questions': [{'score': 50}, {'score': 40}]})
        self.assertEqual(result['overall_score'], 45.0)
        self.assertEqual(result['grade'], 'Jiddiy yaxshilash kerak')

    @override_settings(**LLM_ON)
    def test_the_overall_score_is_computed_from_the_items_not_taken_from_the_model(self):
        # haqiqiy holat (gpt-4o-mini): savollar 100/0/100, model esa umumiy ball 100 bergan
        result = ai_grader.clean_result({'overall_score': 100, 'questions': [{'score': 100}, {'score': 0}, {'score': 100}]})
        self.assertEqual(result['overall_score'], 66.7)
        # savollar 100/0, model umumiy 0 (yoki 80) bergan
        self.assertEqual(ai_grader.clean_result({'overall_score': 0, 'questions': [{'score': 100}, {'score': 0}]})['overall_score'], 50.0)
        self.assertEqual(ai_grader.clean_result({'overall_score': 80, 'questions': [{'score': 100}, {'score': 0}]})['overall_score'], 50.0)

    @override_settings(**LLM_ON)
    def test_item_weights_from_the_assignment_points_are_respected(self):
        result = ai_grader.clean_result({'overall_score': 10, 'questions': [
            {'score': 100, 'weight': 60}, {'score': 40, 'weight': 40}]})
        self.assertEqual(result['overall_score'], 76.0)  # (100*60 + 40*40) / 100

    @override_settings(**LLM_ON)
    def test_broken_weights_count_as_equal(self):
        for bad in (0, -3, 'x', None, float('inf'), 5000):
            result = ai_grader.clean_result({'questions': [{'score': 100, 'weight': bad}, {'score': 50}]})
            self.assertEqual(result['overall_score'], 75.0, bad)

    @override_settings(**LLM_ON)
    def test_items_without_a_score_do_not_count(self):
        result = ai_grader.clean_result({'overall_score': 99, 'questions': [{'score': 80}, {'analysis': "bahosiz"}]})
        self.assertEqual(result['overall_score'], 80.0)

    def test_prompt_defines_scores_as_percentages_and_caps_a_wrong_answer(self):
        for phrase in ('PERCENTAGE', 'never raw points', 'weighted average', '"weight"', 'wrong final answer must not get more than 60'):
            self.assertIn(phrase, ai_grader._SYSTEM)

    @override_settings(**LLM_ON)
    def test_empty_or_unreadable_work_has_no_score(self):
        result = ai_grader.clean_result({'overall_score': None, 'questions': [], 'summary': {'weaknesses': ['bo\'sh']}})
        self.assertIsNone(result['overall_score'])
        self.assertEqual(result['grade'], '')
        self.assertEqual(json.dumps(result['questions']), '[]')

    def test_html_task_text_is_flattened(self):
        text = ai_grader._html_to_text('<p>Birinchi &amp; ikkinchi</p><ul><li>A</li><li>B</li></ul>')
        self.assertEqual(text, 'Birinchi & ikkinchi\nA\nB')


IELTS_REPLY = {
    'task': 2, 'word_count': 0,
    'criteria': {name: {'band': band, 'comment': f'{name} comment', 'evidence': 'a quote'}
                 for name, band in (('task', 6.0), ('coherence', 6.5), ('lexical', 6.0), ('grammar', 5.5))},
    'errors': [{'quote': 'people is', 'issue': 'agreement', 'correction': 'people are'}],
    'strengths': ['Clear position'], 'improvements': ['Vary sentence structures'], 'upgraded_paragraph': 'Better.',
}


@override_settings(**LLM_ON)
class IeltsWritingHomeworkTests(HomeworkBase):
    """Ingliz tili + "writing" ko'nikmasi: umumiy baholash o'rniga IELTS 4 mezoni bo'yicha band."""

    def setUp(self):
        super().setUp()
        patcher = patch('apps.quizzes.llm.requests.post', side_effect=FakeGrader(completion(IELTS_REPLY)))
        self.fake = patcher.start()
        self.addCleanup(patcher.stop)

    def checking(self, subject, skill='writing'):
        Course.objects.filter(pk=self.course.pk).update(subject=subject)
        assignment = self.assignment(skill_key=skill, title='Writing Task 2', description='Discuss both views.')
        resp = self.submit(assignment, SimpleUploadedFile(
            'essay.pdf', make_pdf('Some people think that technology isolates us from each other. ' * 40),
            content_type='application/pdf'))
        self.assertEqual(resp.status_code, 201, resp.content)
        return Submission.objects.get(pk=resp.data['id'])

    def test_an_english_writing_assignment_is_graded_with_ielts_bands(self):
        submission = self.checking('english')
        services.sync_ai_results()
        submission.refresh_from_db()
        self.assertEqual(submission.status, 'pending_review')
        result = submission.result
        self.assertEqual(result['grade'], 'IELTS Writing Band 6')  # (6 + 6.5 + 6 + 5.5) / 4 = 6.0
        self.assertEqual(result['ielts']['task'], 2)
        self.assertEqual(len(result['ielts']['criteria']), 4)
        self.assertEqual(submission.overall_score, round(6 / 9 * 100, 1))
        self.assertIn('Task Response', result['questions'][0]['question'])

    def test_other_subjects_and_skills_keep_the_general_grader(self):
        for subject, skill in (('math', 'writing'), ('english', 'reading'), ('english', '')):
            self.fake.reset_mock()
            self.fake.side_effect = FakeGrader()
            submission = self.checking(subject, skill)
            services.sync_ai_results()
            submission.refresh_from_db()
            self.assertNotIn('ielts', submission.result, (subject, skill))
