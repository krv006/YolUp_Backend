"""Test muddati (`due_at`) o'tgach yopiladi: yangi urinish boshlab ham, topshirib ham bo'lmaydi (2026-12-05).
Guruh chatidagi "Darslar": `?ordering=relevance` — hozirgi dars tepada."""
from datetime import timedelta

from django.utils import timezone

from apps.lessons.models import Lesson

from .models import QuizSession
from .tests_limits import LimitsBase


class QuizDeadlineTests(LimitsBase):
    def past(self, **kwargs):
        return self.make_quiz(due_at=timezone.now() - timedelta(hours=1), **kwargs)

    def test_overdue_quiz_cannot_be_started_or_submitted_and_hides_questions(self):
        quiz = self.past(time_limit_minutes=20)
        data = self.take(quiz=quiz)
        self.assertTrue(data['is_closed'])
        self.assertEqual(data['questions'], [])
        r = self.start(quiz=quiz)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['error']['code'], 'quiz_closed')
        self.assertFalse(QuizSession.objects.filter(quiz=quiz).exists())

        untimed = self.past()
        self.assertEqual(self.take(quiz=untimed)['questions'], [])
        q = untimed.questions.first()
        r = self.submit([{'question': str(q.id), 'selected_option': str(q.options.first().id)}], quiz=untimed)
        self.assertEqual(r.status_code, 400)

        row = next(i for i in self.api(self.student).get('/api/v1/quizzes/').data['results'] if str(i['id']) == str(quiz.id))
        self.assertTrue(row['is_closed'])
        self.assertIsNone(row['session_ends_at'])

    def test_session_started_after_the_deadline_does_not_reopen_the_quiz(self):
        """Avval bloklanmagan paytda (muddatdan keyin) boshlangan seans — "Davom etish · 19:56" ham ishlamaydi."""
        quiz = self.past(time_limit_minutes=20)
        now = timezone.now()
        QuizSession.objects.create(quiz=quiz, student=self.student, started_at=now, ends_at=now + timedelta(minutes=20))
        self.assertTrue(self.take(quiz=quiz)['is_closed'])
        self.assertEqual(self.start(quiz=quiz).status_code, 400)

    def test_attempt_started_before_the_deadline_can_be_finished(self):
        quiz = self.make_quiz(due_at=timezone.now() + timedelta(minutes=5), time_limit_minutes=20)
        self.assertEqual(self.start(quiz=quiz).status_code, 200)
        data = self.take(quiz=quiz)
        QuizSession.objects.filter(quiz=quiz).update(started_at=timezone.now() - timedelta(minutes=3))
        quiz.due_at = timezone.now() - timedelta(minutes=1)  # muddat yechish davomida o'tdi
        quiz.save(update_fields=['due_at'])
        self.assertFalse(self.take(quiz=quiz)['is_closed'])
        self.quiz = quiz
        r = self.submit(self.answers_for(data), quiz=quiz)
        self.assertEqual(r.status_code, 201, r.content)

    def test_open_quiz_and_teacher_view(self):
        quiz = self.make_quiz(due_at=timezone.now() + timedelta(days=1))
        self.assertFalse(self.take(quiz=quiz)['is_closed'])
        overdue = self.past()
        row = next(i for i in self.api(self.teacher).get('/api/v1/quizzes/').data['results'] if str(i['id']) == str(overdue.id))
        self.assertTrue(row['is_closed'])


class LessonRelevanceOrderTests(LimitsBase):
    def lesson(self, days, status=Lesson.Status.FINISHED, title=''):
        return Lesson.objects.create(
            course=self.course, title=title, starts_at=timezone.now() + timedelta(days=days), duration_min=45, status=status,
        )

    def test_live_then_nearest_upcoming_then_newest_past(self):
        old = self.lesson(-10)
        recent = self.lesson(-1)
        missed = self.lesson(-3, Lesson.Status.SCHEDULED)
        far = self.lesson(7, Lesson.Status.SCHEDULED)
        soon = self.lesson(1, Lesson.Status.SCHEDULED)
        live = self.lesson(0, Lesson.Status.LIVE)
        r = self.api(self.student).get(f'/api/v1/lessons/?course={self.course.id}&ordering=relevance&page_size=100')
        self.assertEqual(r.status_code, 200, r.content)
        ids = [str(i['id']) for i in r.data['results']]
        self.assertEqual(ids, [str(x.id) for x in (live, soon, far, recent, missed, old)])

        plain = self.api(self.student).get(f'/api/v1/lessons/?course={self.course.id}&ordering=starts_at&page_size=100')
        self.assertEqual([str(i['id']) for i in plain.data['results']][0], str(old.id))  # boshqa tartiblar o'zgarmadi
