"""Test mantig'i: kechiktirib ochilgan test xabari, natija ulashish, parallel boshlash/topshirish (2026-12-22 tekshiruvi)."""
import threading
from datetime import timedelta

from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import ParentChildLink, User
from apps.lessons.models import Course, Enrollment
from apps.notifications.models import Notification, NotificationRecipient

from . import services
from .models import Option, Question, Quiz, QuizAttempt, QuizSession
from .tests_question_types import QuizTestBase

SINGLE = [{'type': 'single', 'text': 'S', 'points': 1, 'options': [
    {'text': 'a', 'is_correct': True}, {'text': 'b', 'is_correct': False}]}]


class OpeningNoticeTests(QuizTestBase):
    def create(self, **extra):
        self.auth(self.teacher_token)
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post('/api/v1/quizzes/', {
                'course': self.course_id, 'topic': 'M', 'title': f'O{Quiz.objects.count()}', 'questions': SINGLE, **extra,
            }, format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        return Quiz.objects.get(pk=resp.json()['id'])

    def run_job(self):
        with self.captureOnCommitCallbacks(execute=True):
            call_command('notify_opened_quizzes', verbosity=0)

    def notices(self, quiz):
        return NotificationRecipient.objects.filter(
            user_id=self.child_id, notification__kind='new_quiz', notification__link_id=str(quiz.id)).count()

    def test_a_quiz_that_opens_later_is_announced_once_when_it_opens(self):
        quiz = self.create(opens_at=(timezone.now() + timedelta(hours=1)).isoformat())
        self.run_job()
        self.assertEqual(self.notices(quiz), 0)
        Quiz.objects.filter(pk=quiz.pk).update(opens_at=timezone.now() - timedelta(minutes=1))
        self.run_job()
        self.run_job()
        self.assertEqual(self.notices(quiz), 1)

    def test_a_quiz_announced_at_creation_is_not_announced_again(self):
        quiz = self.create()
        self.run_job()
        self.assertEqual(self.notices(quiz), 1)

    def test_opening_it_early_by_hand_announces_it_at_once(self):
        quiz = self.create(opens_at=(timezone.now() + timedelta(days=1)).isoformat())
        self.auth(self.teacher_token)
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.patch(f'/api/v1/quizzes/{quiz.id}/', {'opens_at': None}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.run_job()
        self.assertEqual(self.notices(quiz), 1)

    def test_drafts_and_expired_quizzes_are_not_announced(self):
        past = timezone.now() - timedelta(minutes=1)
        for changes in ({'status': Quiz.Status.DRAFT}, {'due_at': past}):
            quiz = self.create(opens_at=(timezone.now() + timedelta(hours=1)).isoformat())
            Quiz.objects.filter(pk=quiz.pk).update(opens_at=past - timedelta(minutes=1), **changes)
            self.run_job()
            self.assertEqual(self.notices(quiz), 0, changes)

    def test_the_job_is_scheduled(self):
        from apps.core.management.commands.run_scheduler import JOBS
        self.assertIn('notify_opened_quizzes', [job[0] for job in JOBS])


class ShareResultsTests(QuizTestBase):
    def share(self, quiz_id):
        self.auth(self.teacher_token)
        return self.client.post(f'/api/v1/quizzes/{quiz_id}/share-results/', {'parents': True}, format='json')

    def test_counts_parents_not_students_and_names_an_untitled_quiz(self):
        quiz_id = self.make_quiz(SINGLE).json()['id']
        Quiz.objects.filter(pk=quiz_id).update(title='')
        question = Question.objects.get(quiz_id=quiz_id)
        right = Option.objects.get(question=question, is_correct=True)
        self.assertEqual(self.submit(quiz_id, [{'question': str(question.id), 'selected_option': str(right.id)}]).status_code, 201)
        second = User.objects.create_user('p2', password='x', role=User.Role.PARENT)
        ParentChildLink.objects.create(parent=second, student_id=self.child_id, status=ParentChildLink.Status.APPROVED)
        body = self.share(quiz_id).json()
        self.assertEqual(body['parents_notified'], 2)
        self.assertIn('Mavzu', Notification.objects.get(kind='quiz_result').description)

    def test_a_quiz_without_a_group_is_rejected_cleanly(self):
        quiz = Quiz.objects.create(author=User.objects.get(username='t1'), topic='Bank')
        self.assertEqual(self.share(quiz.id).status_code, 400)


class ParallelAttemptTests(TransactionTestCase):
    """Bir vaqtda kelgan so'rovlar ikkita seans ochmaydi va urinishlar chegarasidan oshmaydi (faqat Postgresda yuradi)."""

    def setUp(self):
        teacher = User.objects.create_user('pt', password='x', role=User.Role.TEACHER, is_approved=True)
        self.student = User.objects.create_user('ps', password='x', role=User.Role.STUDENT)
        course = Course.objects.create(teacher=teacher, title='K', subject='math')
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        self.quiz = Quiz.objects.create(course=course, author=teacher, topic='M', max_attempts=1)
        Question.objects.create(quiz=self.quiz, type='text', text='?', points=1, answer_key={'accepted_answers': ['a']})

    def parallel(self, fn, count=6):
        barrier, results = threading.Barrier(count), []

        def work():
            try:
                barrier.wait()
                results.append(fn())
            except ValidationError as exc:
                results.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=work) for _i in range(count)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(len(results), count)

    @skipUnlessDBFeature('has_select_for_update')
    def test_starting_twice_opens_one_session(self):
        self.parallel(lambda: services.start_quiz(student=self.student, quiz=self.quiz))
        self.assertEqual(QuizSession.objects.count(), 1)

    @skipUnlessDBFeature('has_select_for_update')
    def test_submitting_twice_respects_the_attempt_limit(self):
        self.parallel(lambda: services.submit_attempt(student=self.student, quiz=self.quiz, answers=[]))
        self.assertEqual(QuizAttempt.objects.count(), 1)


class QuizAudienceViewsTests(QuizTestBase):
    """Test ekranlari: topshirmaganlar ro'yxati, o'quvchiga statistika, guruhsiz testdan mini-test."""

    def setUp(self):
        super().setUp()
        self.quiz = Quiz.objects.get(pk=self.make_quiz(SINGLE).json()['id'])
        self.child = User.objects.get(pk=self.child_id)
        self.other = User.objects.create_user('qa_other', password='x', role=User.Role.STUDENT)
        Enrollment.objects.create(course_id=self.course_id, student=self.other, status=Enrollment.Status.APPROVED)

    def test_only_students_who_were_given_the_quiz_are_listed_as_missing(self):
        self.quiz.assigned_students.set([self.child])
        self.auth(self.teacher_token)
        rows = self.client.get(f'/api/v1/quizzes/{self.quiz.id}/not-attempted/').json()
        self.assertEqual([r['id'] for r in rows], [str(self.child.pk)])

    def test_a_student_does_not_see_question_texts_before_taking_the_quiz(self):
        def attempt(student):
            row = QuizAttempt.objects.create(quiz=self.quiz, student=student, score=1, max_score=1)
            row.answers.create(question=self.quiz.questions.get(), is_correct=True)

        attempt(self.other)
        self.auth(self.child_token)
        url = f'/api/v1/quizzes/{self.quiz.id}/stats/'
        self.assertEqual(self.client.get(url).json(), [])
        attempt(self.child)
        self.assertEqual([r['attempts_count'] for r in self.client.get(url).json()], [2])

    @override_settings(OPENAI_API_KEY='sk-test')
    def test_a_mini_test_can_be_made_from_a_quiz_without_a_group(self):
        teacher = Course.objects.get(pk=self.course_id).teacher
        Quiz.objects.filter(pk=self.quiz.pk).update(course=None, author=teacher)
        self.auth(self.teacher_token)
        resp = self.client.post('/api/v1/quizzes/ai-generate/mini/', {
            'quiz_id': str(self.quiz.pk), 'wrong_question_ids': [str(self.quiz.questions.get().pk)]}, format='json')
        self.assertEqual(resp.status_code, 202, resp.content)
