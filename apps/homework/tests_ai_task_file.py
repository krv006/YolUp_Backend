"""Vazifa faylini AI o'qiy olmasa: shartsiz baholamaydi, o'qituvchi sababini ko'radi."""
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import override_settings

from . import ai_client, services
from .models import Assignment, Submission
from .tests_ai_service import AI_ON, AI_RESULT, response
from .tests_hardening import HomeworkBase


@override_settings(**AI_ON)
class UnreadableTaskFileTests(HomeworkBase):
    def with_file(self, name='vazifa.png', content=b'\x89PNG not really', **fields):
        pk = self.assignment()
        Assignment.objects.filter(pk=pk).update(**{'description': '', 'body': '', **fields})
        a = Assignment.objects.get(pk=pk)
        a.attachment.save(name, ContentFile(content), save=False)
        a.attachment_name = name
        a.save()
        return a

    def test_task_only_in_an_unreadable_file_goes_to_the_teacher(self):
        a = self.with_file()
        with patch('apps.homework.ai_client.requests.post') as post:
            resp = self.submit(str(a.pk))
        self.assertEqual(resp.status_code, 201, resp.content)
        post.assert_not_called()
        sub = Submission.objects.get()
        self.assertEqual((sub.status, sub.error), (Submission.Status.PENDING_REVIEW, ai_client.TASK_FILE_BLOCKED))

    def test_written_task_is_sent_and_the_teacher_is_warned_about_the_file(self):
        a = self.with_file(description='5-mashqni yeching')
        with patch('apps.homework.ai_client.requests.post', return_value=response(200, {'id': 'ext-1'})) as post:
            self.submit(str(a.pk))
        self.assertIn('could not be read', post.call_args.kwargs['data']['task_text'])
        done = response(200, {'status': 'pending_review', 'ai_result': AI_RESULT})
        with patch('apps.homework.ai_client.requests.get', return_value=done):
            services.sync_ai_results()
        sub = Submission.objects.get()
        self.assertEqual((sub.status, sub.error), (Submission.Status.PENDING_REVIEW, ai_client.TASK_FILE_SKIPPED))

    def test_a_scanned_pdf_with_a_stamp_on_every_page_counts_as_unread(self):
        a = self.with_file('vazifa.pdf', b'%PDF')
        with patch.object(ai_client.material_text, 'extract_text', return_value='\n\n'.join(['Scanned with CamScanner'] * 12)):
            self.assertTrue(ai_client.task_file_unread(a))
        with patch.object(ai_client.material_text, 'extract_text', return_value='1-mashq: tenglamani yeching va javobni tekshiring.'):
            self.assertFalse(ai_client.task_file_unread(a))

    def test_a_long_file_does_not_push_the_open_questions_out(self):
        a = self.with_file('vazifa.txt', b'shart ' * 3000)
        a.questions.create(type='long', text='Nega osmon moviy?', points=5)
        text = ai_client.task_text(a)
        self.assertIn('Nega osmon moviy?', text)
        self.assertIn('Task file text:', text)
        self.assertLessEqual(len(text), ai_client.TASK_CHARS)

    def test_an_unexpected_error_while_preparing_still_reaches_the_teacher(self):
        a = self.with_file(description='5-mashqni yeching')
        with patch.object(ai_client, 'build_upload', side_effect=OSError('disk')), \
                patch.object(services, '_notify_new_submission') as notify:
            resp = self.submit(str(a.pk))
        self.assertEqual(resp.status_code, 201, resp.content)
        notify.assert_called_once()
        self.assertEqual(Submission.objects.get().status, Submission.Status.PENDING_REVIEW)

    def test_a_short_readable_file_is_included(self):
        a = self.with_file('vazifa.txt', b'2+2=?')
        self.assertIn('Task file text:\n2+2=?', ai_client.task_text(a))
        self.assertFalse(ai_client.task_file_unread(a))
