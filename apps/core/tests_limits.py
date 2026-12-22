"""Mantiqsiz son, sana va juda uzun matn shu maydon bo'yicha tushunarli 400 bilan qaytadi (2026-12-22)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.chat.models import ChatRoom
from apps.homework.models import Assignment
from apps.lessons.models import Attendance, Course, Enrollment, Lesson
from apps.quizzes.models import BankQuestion, Quiz

FAR = ('9999-12-31T23:59:59Z', '2126-01-01T00:00:00Z', '0001-01-01T00:00:00Z')
QUESTION = {'type': 'single', 'text': '2+2?', 'options': [{'text': '4', 'is_correct': True}, {'text': '5'}]}


class LimitTests(APITestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='lim_t', password='x', role='teacher', is_approved=True)
        self.student = User.objects.create_user(username='lim_s', password='x', role='student')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        self.soon = timezone.now() + timedelta(days=2)
        self.client.force_authenticate(self.teacher)

    def refused(self, method, url, data, field):
        response = getattr(self.client, method)(url, data, format='json')
        self.assertEqual(response.status_code, 400, (data.keys(), response.content[:300]))
        details = response.json()['error']['details']
        self.assertIn(field, str(details), response.content[:300])
        self.assertNotIsInstance(details.get(field), dict, details)

    def quiz(self, **extra):
        return {'course': str(self.course.id), 'topic': 'Kasrlar', 'questions': [QUESTION], **extra}

    def test_reminder_minutes_fit_in_a_day(self):
        self.refused('patch', '/api/v1/auth/me/', {'lesson_reminder_minutes': 44444444}, 'lesson_reminder_minutes')
        self.assertEqual(self.client.patch('/api/v1/auth/me/', {'lesson_reminder_minutes': 1440}, format='json').status_code, 200)

    def test_quiz_dates(self):
        for value in FAR:
            for field in ('due_at', 'opens_at'):
                self.refused('post', '/api/v1/quizzes/', self.quiz(**{field: value}), field)
        self.assertFalse(Quiz.objects.exists())
        quiz = Quiz.objects.create(author=self.teacher, course=self.course, topic='A', title='A')
        for value in FAR:
            self.refused('patch', f'/api/v1/quizzes/{quiz.id}/', {'due_at': value}, 'due_at')
            self.refused('post', f'/api/v1/quizzes/{quiz.id}/assign/', {'course': str(self.course.id), 'due_at': value}, 'due_at')

    def test_quiz_cannot_close_before_it_opens(self):
        early, late = self.soon.isoformat(), (self.soon + timedelta(days=1)).isoformat()
        self.refused('post', '/api/v1/quizzes/', self.quiz(opens_at=late, due_at=early), 'due_at')
        quiz = Quiz.objects.create(author=self.teacher, course=self.course, topic='A', title='A', opens_at=self.soon + timedelta(days=1))
        self.refused('patch', f'/api/v1/quizzes/{quiz.id}/', {'due_at': early}, 'due_at')

    def test_quiz_numbers(self):
        self.refused('post', '/api/v1/quizzes/', self.quiz(questions=[{**QUESTION, 'order': 10 ** 12}]), 'order')
        self.refused('post', '/api/v1/quizzes/', self.quiz(questions_per_attempt=10 ** 12), 'questions_per_attempt')
        self.refused('post', '/api/v1/quizzes/', self.quiz(
            questions=[{'type': 'fill_blank', 'text': '{{' + '9' * 6000 + '}}', 'blanks': [{'answers': ['a']}]}]), 'blanks')

    def test_lesson_dates(self):
        body = {'course': str(self.course.id), 'title': 'Dars', 'duration_min': 45}
        self.refused('post', '/api/v1/lessons/', {**body, 'starts_at': FAR[0]}, 'starts_at')
        lesson = Lesson.objects.create(course=self.course, starts_at=self.soon, duration_min=45)
        self.refused('patch', f'/api/v1/lessons/{lesson.id}/', {'starts_at': FAR[1]}, 'starts_at')
        self.refused('post', f'/api/v1/courses/{self.course.id}/schedule/', {
            'days': [0], 'start_time': '10:00', 'end_time': '11:00', 'weeks': 2, 'start_date': '9999-12-01'}, 'start_date')

    def test_homework_due_date(self):
        for value in FAR:
            self.refused('post', '/api/v1/homework/assignments/', {
                'course_id': str(self.course.id), 'title': 'Vazifa', 'due_at': value}, 'due_at')
        self.assertFalse(Assignment.objects.exists())

    def test_old_due_date_sent_back_unchanged_is_kept(self):
        """Forma eski vazifani saqlaganda o'zgarmagan muddatni qaytaradi: tahrir to'xtab qolmasin."""
        old = timezone.now() - timedelta(days=1200)
        item = Assignment.objects.create(course=self.course, author=self.teacher, title='Eski', due_at=old)
        quiz = Quiz.objects.create(author=self.teacher, course=self.course, topic='Eski', title='Eski', due_at=old)
        for url in (f'/api/v1/homework/assignments/{item.id}/', f'/api/v1/quizzes/{quiz.id}/'):
            response = self.client.patch(url, {'title': 'Yangi nom', 'due_at': old.isoformat()}, format='json')
            self.assertEqual(response.status_code, 200, response.content[:300])

    def test_exam_date(self):
        quiz = Quiz.objects.create(author=self.teacher, course=self.course, topic='A', title='A')
        self.refused('post', '/api/v1/exams/', {
            'course': str(self.course.id), 'template': 'ielts', 'title': 'Mock', 'starts_at': FAR[1],
            'sections': [{'key': 'listening', 'quiz': str(quiz.id)}]}, 'starts_at')

    def test_long_texts(self):
        long = 'x' * 20001
        lesson = Lesson.objects.create(course=self.course, starts_at=self.soon, duration_min=45)
        quiz = Quiz.objects.create(author=self.teacher, course=self.course, topic='A', title='A')
        self.refused('patch', f'/api/v1/lessons/{lesson.id}/', {'note': long}, 'note')
        self.refused('patch', f'/api/v1/courses/{self.course.id}/', {'description': long}, 'description')
        self.refused('patch', f'/api/v1/quizzes/{quiz.id}/', {'description': long}, 'description')
        self.refused('post', '/api/v1/chat/channels/', {'title': 'Kanal', 'description': long}, 'description')
        self.refused('post', '/api/v1/homework/assignments/', {
            'course_id': str(self.course.id), 'title': 'x' * 201}, 'title')
        self.refused('post', '/api/v1/homework/assignments/', {
            'course_id': str(self.course.id), 'title': 'V', 'description': long}, 'description')

    def test_channel_update_checks_types(self):
        room = self.client.post('/api/v1/chat/channels/', {'title': 'Kanal'}, format='json').json()
        url = f"/api/v1/chat/channels/{room['id']}/"
        self.refused('patch', url, {'title': {'a': 1}}, 'title')
        self.refused('patch', url, {'description': ['a']}, 'description')

    def test_attendance_note_checks_type_and_length(self):
        lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), duration_min=45, status='finished')
        row = Attendance.objects.create(lesson=lesson, student=self.student)
        url = f'/api/v1/attendance/{row.id}/'
        self.refused('patch', url, {'teacher_note': {'a': 1}}, 'teacher_note')
        self.refused('patch', url, {'late_reason': 'x' * 201}, 'late_reason')
        self.assertEqual(self.client.patch(url, {'late_reason': 'Yo‘lda qoldi'}, format='json').status_code, 200)

    def test_support_text_is_refused_not_cut(self):
        url = '/api/v1/support/tickets/'
        for data, field in (({'subject': 'x' * 201, 'message': 'a'}, 'subject'), ({'subject': 'a', 'message': 'x' * 5001}, 'message')):
            response = self.client.post(url, data, format='json')
            self.assertEqual(response.status_code, 400, field)
            self.assertIn(field, response.json()['error']['details'])
        ticket = self.client.post(url, {'subject': 'a', 'message': 'b'}, format='json').json()
        reply = self.client.post(f"{url}{ticket['id']}/reply/", {'message': 'x' * 5001}, format='json')
        self.assertEqual(reply.status_code, 400, reply.content)

    def test_other_texts_are_refused_not_cut(self):
        """Bank testi nomi, topshiriq qoralamasi, shikoyat izohi va dars yozuvi nomi jim qirqilmaydi."""
        BankQuestion.objects.create(teacher=self.teacher, text='Kasrlar: 2+2?', payload=QUESTION)
        self.refused('post', '/api/v1/quizzes/ai-generate/bank/', {'topic': 'kasrlar', 'title': 'x' * 201}, 'title')
        lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now(), duration_min=45, status='live')
        for title in ('x' * 201, ['x']):
            self.refused('post', f'/api/v1/lessons/{lesson.id}/finish/', {'recording_title': title}, 'recording_title')
        lesson.refresh_from_db()
        self.assertEqual(lesson.status, 'live')
        item = Assignment.objects.create(course=self.course, author=self.teacher, title='V', due_at=self.soon)
        room = ChatRoom.objects.create(kind='direct', teacher=self.teacher, student=self.student, direct_status='active')
        self.client.force_authenticate(self.student)
        self.refused('put', f'/api/v1/homework/assignments/{item.id}/draft/', {'comment': 'x' * 20001}, 'comment')
        self.refused('post', f'/api/v1/chat/rooms/{room.id}/report/', {'reason': 'other', 'comment': 'x' * 1001}, 'comment')

    def test_exam_template_item_names_are_refused_not_cut(self):
        item = {'key': 'a', 'title': 'Mavzu', 'type': 'section', 'minutes': 10}
        body = {'name': 'Shablon', 'items': [item], 'scoring': {'scale': 100}}
        self.assertEqual(self.client.post('/api/v1/exams/templates/', body, format='json').status_code, 201)
        for extra in ({'title': 'x' * 201}, {'title': {'a': 1}}, {'group': 'x' * 51}):
            self.refused('post', '/api/v1/exams/templates/', {**body, 'items': [{**item, **extra}]}, 'items')

    def test_a_too_short_phone_is_the_users_mistake(self):
        self.client.force_authenticate(None)
        self.refused('post', '/api/v1/auth/register/phone/request/', {'phone': '44444444'}, 'phone')

    def test_club_description_is_limited(self):
        response = self.client.post('/api/v1/clubs/', {'title': 'Klub', 'description': 'x' * 5001}, format='json')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('description', response.json()['error']['details'])

    def test_staff_question_in_own_ticket_waits_for_an_answer(self):
        admin = User.objects.create_user(username='lm_admin', password='x', role='admin')
        self.client.force_authenticate(admin)
        ticket = self.client.post('/api/v1/support/tickets/', {'subject': 'a', 'message': 'b'}, format='json').json()
        reply = self.client.post(f"/api/v1/support/tickets/{ticket['id']}/reply/", {'message': 'yana'}, format='json')
        self.assertEqual((reply.status_code, reply.json()['status']), (200, 'open'), reply.content)
