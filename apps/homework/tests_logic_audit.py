"""Backend auditi (2026-12-22): vazifa muddati, qayta topshirish, eslatmalar, sonlar va ruxsatlar."""
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from apps.accounts.models import User
from apps.lessons.models import Enrollment
from apps.notifications.models import NotificationRecipient

from . import services
from .models import Assignment, Submission, SubmissionAnswer, SubmissionDraft
from .tests_hardening import HomeworkBase, make


class LogicBase(HomeworkBase):
    def setUp(self):
        super().setUp()
        self.student2 = make('s2', User.Role.STUDENT)
        Enrollment.objects.create(course=self.course, student=self.student2, status=Enrollment.Status.APPROVED)
        self.outsider = make('s9', User.Role.STUDENT)

    def resubmit(self, submission_id):
        return self.api(self.teacher).post(f'/api/v1/homework/submissions/{submission_id}/request-resubmit/', {}, format='json')

    def notes(self, user, kind):
        return NotificationRecipient.objects.filter(user=user, notification__kind=kind)

    def expire(self, aid, **delta):
        Assignment.objects.filter(pk=aid).update(due_at=timezone.now() - timedelta(**delta))


class ResubmitTests(LogicBase):
    def test_requested_resubmission_is_accepted_after_the_deadline(self):
        aid = self.assignment(due_at=(timezone.now() + timedelta(days=1)).isoformat(), allow_late=False)
        first = self.submit(aid)
        self.expire(aid, hours=1)
        self.assertEqual(self.resubmit(first.data['id']).status_code, 200)
        self.assertEqual(self.submit(aid).status_code, 201)
        self.assertEqual(self.submit(aid, user=self.student2).status_code, 400)  # hech topshirmagan o'quvchiga muddat tugagan

    def test_only_the_latest_submission_can_be_returned(self):
        aid = self.assignment()
        first = self.submit(aid).data['id']
        Submission.objects.filter(pk=first).update(status=Submission.Status.ERROR)
        self.submit(aid)
        self.assertEqual(self.resubmit(first).status_code, 400)
        self.assertFalse(self.notes(self.student, 'homework_resubmit').exists())


class DeadlineReminderTests(LogicBase):
    def due(self, **delta):
        return (timezone.now() + timedelta(**delta)).isoformat()

    def test_moving_the_deadline_arms_the_reminders_again(self):
        aid = self.assignment(due_at=self.due(days=1))
        now = timezone.now()
        Assignment.objects.filter(pk=aid).update(
            reminder_halfway_sent_at=now, reminder_1h_sent_at=now, reminder_parents_sent_at=now)
        self.api(self.teacher).patch(f'/api/v1/homework/assignments/{aid}/', {'title': 'Yangi nom'}, format='json')
        self.assertIsNotNone(Assignment.objects.get(pk=aid).reminder_1h_sent_at)
        self.api(self.teacher).patch(f'/api/v1/homework/assignments/{aid}/', {'due_at': self.due(days=5)}, format='json')
        a = Assignment.objects.get(pk=aid)
        self.assertEqual((a.reminder_halfway_sent_at, a.reminder_1h_sent_at, a.reminder_parents_sent_at), (None, None, None))

    def test_halfway_is_counted_from_the_day_it_was_given(self):
        aid = self.assignment(due_at=self.due(days=2))
        Assignment.objects.filter(pk=aid).update(created_at=timezone.now() - timedelta(days=10))  # qoralama uzoq turgan
        self.assertEqual(services.send_deadline_reminders()['halfway'], 0)

    def test_reminders_have_a_kind_and_respect_muted_kinds(self):
        aid = self.assignment(due_at=self.due(minutes=50))
        Assignment.objects.filter(pk=aid).update(reminder_halfway_sent_at=timezone.now())
        User.objects.filter(pk=self.student2.pk).update(muted_kinds=['homework_reminder'])
        services.send_deadline_reminders()
        self.assertEqual(self.notes(self.student, 'homework_reminder').count(), 1)
        self.assertFalse(NotificationRecipient.objects.filter(user=self.student2, notification__link_id=aid)
                         .exclude(notification__kind='new_assignment').exists())

    def test_a_student_asked_to_resubmit_is_reminded_and_one_who_submitted_is_not(self):
        aid = self.assignment(due_at=self.due(minutes=50))
        Assignment.objects.filter(pk=aid).update(reminder_halfway_sent_at=timezone.now())
        self.resubmit(self.submit(aid).data['id'])
        self.submit(aid, user=self.student2)
        services.send_deadline_reminders()
        self.assertTrue(self.notes(self.student, 'homework_reminder').exists())
        self.assertFalse(self.notes(self.student2, 'homework_reminder').exists())

    def test_teacher_reminder_also_reaches_students_asked_to_resubmit(self):
        aid = self.assignment()
        self.resubmit(self.submit(aid).data['id'])
        self.submit(aid, user=self.student2)
        resp = self.api(self.teacher).post(f'/api/v1/homework/assignments/{aid}/remind/', {}, format='json')
        self.assertEqual(resp.data['notified'], 1)
        self.assertTrue(self.notes(self.student, 'homework_reminder').exists())


class NotificationFailureTests(LogicBase):
    def fail_for(self, victim):
        from apps.notifications import services as notifications
        real = notifications.send_notification

        def flaky(**kwargs):
            if kwargs.get('user_id') == victim.pk or victim.pk in (kwargs.get('user_ids') or []):
                raise RuntimeError('boom')
            return real(**kwargs)
        return patch('apps.notifications.services.send_notification', flaky)

    def test_one_failed_notice_neither_hides_the_assignment_nor_the_other_notices(self):
        with self.fail_for(self.student):
            aid = self.assignment()  # 201
        self.assertTrue(self.notes(self.student2, 'new_assignment').exists())
        with self.fail_for(self.student):
            resp = self.api(self.teacher).post(f'/api/v1/homework/assignments/{aid}/remind/', {}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.data['notified'], 1)


class CountsTests(LogicBase):
    def test_students_who_left_are_not_counted_as_submitted(self):
        aid = self.assignment()
        self.submit(aid)
        self.submit(aid, user=self.student2)
        Enrollment.objects.filter(student=self.student2).delete()
        row = next(r for r in self.api(self.teacher).get('/api/v1/homework/assignments/').data if r['id'] == aid)
        self.assertEqual((row['submitted_count'], row['students_count']), (1, 1))
        stats = self.api(self.teacher).get(f'/api/v1/homework/assignments/{aid}/').data['stats']
        self.assertEqual((stats['submitted_count'], stats['students_count']), (1, 1))


class DraftAccessTests(LogicBase):
    def test_draft_needs_membership_and_a_visible_assignment(self):
        aid = self.assignment()
        url = f'/api/v1/homework/assignments/{aid}/draft/'
        for method in ('get', 'put', 'delete'):
            self.assertEqual(getattr(self.api(self.outsider), method)(url, {'comment': 'x'}, format='json').status_code, 403, method)
        self.assertFalse(SubmissionDraft.objects.exists())
        self.assertEqual(self.api(self.student).put(url, {'comment': 'x'}, format='json').status_code, 200)
        hidden = self.assignment(status='draft')
        self.assertEqual(self.api(self.student).get(f'/api/v1/homework/assignments/{hidden}/draft/').status_code, 404)


class ReviewAtomicTests(LogicBase):
    def test_a_refused_review_saves_no_answer_scores(self):
        aid = self.assignment(questions=[{'type': 'short', 'text': 'Nega?', 'points': 5}])
        question = Assignment.objects.get(pk=aid).questions.get()
        resp = self.api(self.student).post(f'/api/v1/homework/assignments/{aid}/submit/', {
            'answers': [{'question_id': str(question.id), 'answer': 'chunki'}]}, format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        bad = self.review(resp.data['id'], {'answer_scores': {str(question.id): 4}, 'grade': 9})
        self.assertEqual(bad.status_code, 400, bad.content)
        self.assertIsNone(SubmissionAnswer.objects.get().final_score)

    def test_a_refused_update_changes_nothing(self):
        aid = self.assignment()
        resp = self.api(self.teacher).patch(f'/api/v1/homework/assignments/{aid}/', {
            'questions': [{'type': 'short', 'text': 'Nega?', 'points': 5}], 'status': 'draft'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(Assignment.objects.get(pk=aid).questions.exists())


class QuestionOrderTests(LogicBase):
    """AI javoblarni raqami bo'yicha baholaydi: unga yuborilgan tartib savollar tartibi bilan bir xil bo'lishi shart."""

    def test_answers_are_numbered_in_the_order_of_the_questions(self):
        from . import questions as hw_questions

        aid = self.assignment()
        assignment = Assignment.objects.get(pk=aid)
        hw_questions.set_questions(assignment, hw_questions.clean_questions(
            [{'type': 'long', 'text': f'Savol-{i}'} for i in range(6)]))
        ordered = list(assignment.questions.all())
        submission = Submission.objects.create(assignment=assignment, student=self.student)
        hw_questions.save_answers(submission, [(q, f'Javob-{q.order}') for q in reversed(ordered)])
        text = hw_questions.open_answers_text(submission)
        positions = [text.index(f'Question {i + 1} (1 points): Savol-{i}\nStudent answer: Javob-{i}') for i in range(6)]
        self.assertEqual(positions, sorted(positions))

    def test_malformed_questions_are_refused_not_a_server_error(self):
        from rest_framework.exceptions import ValidationError

        from . import questions as hw_questions

        for bad in ({'options': 5}, {'options': 'ab'}, {'text': {'a': 1}}):
            with self.assertRaises(ValidationError, msg=bad):
                hw_questions.clean_questions([{'type': 'single', 'text': 'S', 'options': ['a', 'b'], 'correct': [0], **bad}])
        kept = hw_questions.clean_questions([{'type': 'long', 'text': 'a\x00b'}])  # NUL Postgresga yozilmaydi
        self.assertEqual(kept[0]['text'], 'ab')


class AverageScoreTests(LogicBase):
    def test_only_the_latest_attempt_of_current_students_counts(self):
        aid = self.assignment()
        for student, score in ((self.student, 20), (self.student, 80), (self.outsider, 0)):
            Submission.objects.create(
                assignment_id=aid, student=student, status=Submission.Status.DONE, overall_score=score)
        stats = self.api(self.teacher).get(f'/api/v1/homework/assignments/{aid}/').json()['stats']
        self.assertEqual((stats['submitted_count'], stats['avg_score']), (1, 80.0))


class AllOrNothingTests(LogicBase):
    def test_a_failed_publish_leaves_no_half_made_assignment(self):
        before = Assignment.objects.count()
        with patch('apps.homework.services._publish', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                services.create_assignment(teacher=self.teacher, course_id=self.course.id, title='V')
        self.assertEqual(Assignment.objects.count(), before)
