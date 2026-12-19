"""O'qituvchi tahlili: umumiy ko'rinish, guruh va o'quvchi (`/analytics/teacher/...`)."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.homework.models import Assignment, Submission
from apps.lessons.models import Attendance, Course, Enrollment, FocusEvent, Lesson, LessonRating
from apps.quizzes.models import AnswerResponse, Question, Quiz, QuizAttempt

BASE = '/api/v1/analytics/teacher'


class TeacherAnalyticsTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.teacher = User.objects.create(username='t1', role=User.Role.TEACHER, is_approved=True)
        self.aziza = User.objects.create(username='aziza', first_name='Aziza', role=User.Role.STUDENT)
        self.bobur = User.objects.create(username='bobur', first_name='Bobur', role=User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        for student in (self.aziza, self.bobur):
            self.join(self.course, student)
        self.client = APIClient()
        self.client.force_authenticate(self.teacher)

    # --- yordamchilar ---
    def ago(self, days=0, **extra):
        return self.now - timedelta(days=days, **extra)

    def join(self, course, student, days=365):
        return Enrollment.objects.create(course=course, student=student, status='approved', joined_at=self.ago(days))

    def lesson(self, days, *present, course=None, **extra):
        extra.setdefault('status', Lesson.Status.FINISHED)
        lesson = Lesson.objects.create(course=course or self.course, starts_at=self.ago(days), duration_min=60, **extra)
        for student in present:
            Attendance.objects.create(lesson=lesson, student=student, joined_at=lesson.starts_at)
        return lesson

    def assignment(self, days, **extra):
        return Assignment.objects.create(
            course=extra.pop('course', self.course), title=extra.pop('title', f'V{days}'), due_at=self.ago(days), **extra)

    def submit(self, assignment, student, score=None, days=None, status=None):
        sub = Submission.objects.create(
            assignment=assignment, student=student, file='x.pdf', original_name='x.pdf', overall_score=score,
            grade_value=score / 20 if score is not None else None,
            status=status or (Submission.Status.DONE if score is not None else Submission.Status.PENDING_REVIEW),
        )
        at = self.ago(days) if days is not None else assignment.due_at - timedelta(hours=1)
        Submission.objects.filter(pk=sub.pk).update(created_at=at, reviewed_at=at if score is not None else None)
        return sub

    def quiz(self, days, results=(), course=None, **extra):
        quiz = Quiz.objects.create(
            course=course or self.course, author=self.teacher, topic='T', title=f'Q{days}', due_at=self.ago(days), **extra)
        for student, score in results:
            attempt = QuizAttempt.objects.create(quiz=quiz, student=student, score=score, max_score=10)
            QuizAttempt.objects.filter(pk=attempt.pk).update(created_at=self.ago(days))
        return quiz

    def get(self, path, status=200, **params):
        resp = self.client.get(f'{BASE}/{path}', params)
        self.assertEqual(resp.status_code, status, resp.content)
        return resp.json()

    def student(self, body, user, key='students'):
        return next(s for s in body[key] if s['id'] == str(user.id))

    # --- testlar ---
    def test_empty_teacher_gets_nulls_not_zero_percent(self):
        Course.objects.all().delete()
        for key in ('7d', '30d', '90d', 'all'):
            body = self.get('overview/', range=key)
            self.assertEqual((body['totals']['groups_count'], body['totals']['attendance_rate'], body['totals']['score']), (0, None, None))
            self.assertEqual(len(body['trends']['labels']), len(body['trends']['score']))
            self.assertEqual((body['groups'], body['attention_students'], body['top_students']), ([], [], []))

    def test_overview_totals_and_groups(self):
        self.lesson(1, self.aziza, self.bobur)
        self.lesson(2, self.aziza)
        self.lesson(3, status=Lesson.Status.CANCELLED)
        late = self.assignment(4)
        self.submit(late, self.aziza, 100)
        self.submit(late, self.bobur, 60, days=3)  # muddatdan keyin
        self.assignment(5)  # hech kim topshirmagan
        self.quiz(2, [(self.aziza, 8)])
        other = Course.objects.create(teacher=self.teacher, title='Bo\'sh guruh')
        self.join(other, self.aziza)
        LessonRating.objects.create(lesson=Lesson.objects.filter(status='finished').first(), student=self.aziza, stars=4)

        body = self.get('overview/')
        totals = body['totals']
        self.assertEqual((totals['groups_count'], totals['students_count']), (2, 2))  # o'quvchi takrorlanmaydi
        self.assertEqual((totals['lessons_finished'], totals['lessons_cancelled'], totals['teaching_minutes']), (2, 1, 120))
        self.assertEqual((totals['attendance_rate'], totals['lessons_attended'], totals['lessons_total']), (75.0, 3, 4))
        self.assertEqual((totals['homework_completion'], totals['homework_on_time_rate']), (50.0, 50.0))
        self.assertEqual((totals['quizzes_taken'], totals['quizzes_total']), (1, 2))
        self.assertEqual((totals['score'], totals['homework_score'], totals['quiz_score']), (80.0, 80.0, 80.0))
        self.assertEqual((totals['avg_rating'], totals['rating_count']), (4.0, 1))
        self.assertEqual(body['grade_distribution'], {'5': 1, '4': 0, '3': 1, '2': 0, '1': 0})
        algebra, empty = body['groups']
        self.assertEqual((algebra['title'], algebra['attendance_rate'], algebra['score']), ('Algebra', 75.0, 80.0))
        self.assertEqual((empty['students_count'], empty['attendance_rate'], empty['score']), (1, None, None))

    def test_deltas_compare_with_the_previous_period_and_ranges_filter(self):
        self.lesson(1, self.aziza, self.bobur)
        self.lesson(40, self.aziza)
        body = self.get('overview/')
        self.assertEqual((body['totals']['attendance_rate'], body['deltas']['attendance_rate']), (100.0, 50.0))
        body = self.get('overview/', range='all')
        self.assertEqual((body['totals']['attendance_rate'], body['deltas']['attendance_rate']), (75.0, None))
        self.assertEqual(sum(x is not None for x in body['trends']['attendance_rate']), 2)
        self.assertIsNone(self.get('overview/', range='7d')['deltas']['attendance_rate'])

    def test_trend_buckets_cover_the_whole_period(self):
        self.lesson(0, self.aziza, self.bobur)
        self.lesson(29, self.aziza)
        trend = self.get('overview/')['trends']['attendance_rate']
        self.assertEqual((len(trend), trend[0], trend[-1]), (6, 50.0, 100.0))

    def test_attention_list_explains_why(self):
        for days in (1, 2, 3):
            self.lesson(days, self.aziza)
            self.submit(self.assignment(days), self.aziza, 90)
        body = self.get('overview/')
        self.assertEqual([s['name'] for s in body['attention_students']], ['Bobur'])
        bobur = body['attention_students'][0]
        self.assertEqual((bobur['attention'], bobur['course_title']), ('high', 'Algebra'))
        self.assertEqual({r['code']: r['value'] for r in bobur['reasons']}, {
            'absence_streak': 3, 'low_attendance': 0.0, 'missing_homework': 3})
        self.assertEqual(bobur['reasons'][0]['message'], 'Ketma-ket 3 ta darsga kelmadi')
        self.assertEqual((body['totals']['attention_count'], body['groups'][0]['attention_count']), (1, 1))
        self.assertEqual([s['name'] for s in body['top_students']], ['Aziza'])

    def test_score_drop_is_noticed(self):
        for days, score in ((1, 60), (2, 60), (40, 95), (41, 95)):
            self.submit(self.assignment(days), self.aziza, score)
        row = self.student(self.get(f'courses/{self.course.id}/'), self.aziza)
        self.assertEqual([(r['code'], r['value']) for r in row['reasons']], [('score_drop', 35.0)])
        self.assertEqual((row['attention'], row['deltas']['score']), ('medium', -35.0))

    def test_one_missed_lesson_is_not_a_conclusion(self):
        self.lesson(1, self.aziza)
        self.assertEqual(self.get('overview/')['attention_students'], [])

    def test_lessons_and_homework_before_joining_do_not_count_but_joining_mid_lesson_does(self):
        new = User.objects.create(username='yangi', role=User.Role.STUDENT)
        self.join(self.course, new, days=2)
        self.lesson(5, self.aziza, self.bobur)
        self.assignment(5)
        mid = self.lesson(3, self.aziza, self.bobur)
        Attendance.objects.create(lesson=mid, student=new, joined_at=self.ago(2))  # dars ketayotganda qo'shilib kirgan
        row = self.student(self.get(f'courses/{self.course.id}/'), new)
        self.assertEqual((row['attendance_rate'], row['lessons_total'], row['homework_total']), (100.0, 1, 0))

    def test_only_targeted_students_are_expected(self):
        item, quiz = self.assignment(1), self.quiz(1)
        item.assigned_students.add(self.aziza)
        quiz.assigned_students.add(self.aziza)
        body = self.get(f'courses/{self.course.id}/')
        self.assertEqual((body['assignments'][0]['expected'], body['quizzes'][0]['expected']), (1, 1))
        self.assertEqual(self.student(body, self.bobur)['homework_total'], 0)

    def test_future_draft_and_failed_items_are_not_missing_homework(self):
        self.assignment(-2)  # muddati kelmagan
        self.assignment(1, status=Assignment.Status.DRAFT)
        self.submit(self.assignment(2), self.aziza, status=Submission.Status.ERROR)
        row = self.student(self.get(f'courses/{self.course.id}/'), self.aziza)
        self.assertEqual((row['homework_total'], row['homework_submitted']), (1, 0))

    def test_homework_graded_before_its_deadline_counts_in_every_range(self):
        self.submit(self.assignment(-5), self.aziza, 80, days=1)
        for key in ('7d', '30d', 'all'):
            self.assertEqual(self.get('overview/', range=key)['totals']['score'], 80.0, key)

    def test_resubmission_uses_the_latest_result(self):
        item = self.assignment(1)
        self.submit(item, self.aziza, 40, days=2)
        self.submit(item, self.aziza, 100, days=1)
        row = self.student(self.get(f'courses/{self.course.id}/'), self.aziza)
        self.assertEqual((row['score'], row['score_count'], row['homework_on_time_rate']), (100.0, 1, 100.0))

    def test_course_detail_lists_ranks_and_weak_questions(self):
        lesson = self.lesson(1, self.aziza)
        item = self.assignment(1, title='Kasr')
        self.submit(item, self.aziza, 100)
        self.submit(item, self.bobur)  # tekshiruvda
        quiz = self.quiz(2, [(self.aziza, 9), (self.bobur, 3)])
        hard, easy = (Question.objects.create(quiz=quiz, text=text) for text in ('Qiyin', 'Oson'))
        for index, attempt in enumerate([*quiz.attempts.all(), QuizAttempt.objects.create(
                quiz=quiz, student=self.bobur, score=3, max_score=10)]):
            AnswerResponse.objects.create(attempt=attempt, question=hard, is_correct=index == 0)
            AnswerResponse.objects.create(attempt=attempt, question=easy, is_correct=True)
        body = self.get(f'courses/{self.course.id}/')
        self.assertEqual([(s['name'], s['rank']) for s in body['students']], [('Aziza', 1), ('Bobur', 2)])
        self.assertEqual(body['lessons'][0], {**body['lessons'][0], 'id': str(lesson.id), 'attended': 1, 'expected': 2, 'attendance_rate': 50.0})
        self.assertEqual(body['assignments'][0], {
            **body['assignments'][0], 'title': 'Kasr', 'submitted': 2, 'expected': 2, 'completion': 100.0, 'score': 100.0, 'pending_reviews': 1})
        self.assertEqual((body['quizzes'][0]['taken'], body['quizzes'][0]['score']), (2, 60.0))
        self.assertEqual([(q['text'], q['answers_count'], q['correct_rate']) for q in body['weak_questions']], [('Qiyin', 3, 33.3)])
        self.assertEqual(body['totals']['pending_reviews'], 1)

    def test_student_detail_covers_only_this_teachers_groups(self):
        lesson = self.lesson(1, self.aziza, self.bobur)
        FocusEvent.objects.create(lesson=lesson, student=self.aziza, kind='exit')
        self.lesson(2, self.bobur)
        done, _missing = self.assignment(1), self.assignment(2)
        self.submit(done, self.aziza, 80)
        self.quiz(3, [(self.aziza, 10), (self.bobur, 5)])
        stranger = User.objects.create(username='t2', role=User.Role.TEACHER, is_approved=True)
        foreign = Course.objects.create(teacher=stranger, title='Begona')
        self.join(foreign, self.aziza)
        self.lesson(1, course=foreign)
        second = Course.objects.create(teacher=self.teacher, title='Geometriya')
        self.join(second, self.aziza)

        body = self.get(f'students/{self.aziza.id}/')
        self.assertEqual([g['course_title'] for g in body['groups']], ['Algebra', 'Geometriya'])
        algebra = body['groups'][0]
        self.assertEqual((algebra['rank'], algebra['students_count'], algebra['attendance_rate']), (1, 2, 50.0))
        self.assertEqual(algebra['group_average'], {'attendance_rate': 75.0, 'homework_completion': 25.0, 'score': 76.7})
        self.assertEqual((body['totals']['lessons_total'], body['totals']['score'], body['totals']['focus_exits']), (2, 90.0, 1))
        self.assertEqual([(x['attended'], x['focus_exits']) for x in body['lessons']], [(True, 1), (False, 0)])
        self.assertEqual([(x['status'], x['score']) for x in body['assignments']], [('done', 80.0), ('missing', None)])
        self.assertEqual((body['quizzes'][0]['taken'], body['quizzes'][0]['score']), (True, 100.0))
        self.assertEqual(len(self.get(f'students/{self.aziza.id}/', course=str(second.id))['groups']), 1)
        self.get(f'students/{self.aziza.id}/', status=404, course=str(foreign.id))

    def test_access(self):
        stranger = User.objects.create(username='t2', role=User.Role.TEACHER, is_approved=True)
        self.get('overview/', status=400, range='2y')
        self.client.force_authenticate(stranger)
        self.get(f'courses/{self.course.id}/', status=404)
        self.get(f'students/{self.aziza.id}/', status=404)
        self.client.force_authenticate(self.aziza)
        for path in ('overview/', f'courses/{self.course.id}/', f'students/{self.aziza.id}/'):
            self.get(path, status=403)
        self.client.force_authenticate(User.objects.create(username='t3', role=User.Role.TEACHER, is_approved=False))
        self.get('overview/', status=403)

    def test_query_count_does_not_grow_with_the_data(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def queries():
            with CaptureQueriesContext(connection, ) as ctx:
                self.get('overview/')
            return len(ctx)

        self.lesson(1, self.aziza)
        self.submit(self.assignment(1), self.aziza, 80)
        self.quiz(1, [(self.aziza, 5)])
        before = queries()
        for index in range(4):
            course = Course.objects.create(teacher=self.teacher, title=f'G{index}')
            for number in range(3):
                student = User.objects.create(username=f's{index}{number}', role=User.Role.STUDENT)
                self.join(course, student)
                self.lesson(1, student, course=course)
                self.submit(self.assignment(1, course=course), student, 70)
        self.assertEqual(queries(), before)
