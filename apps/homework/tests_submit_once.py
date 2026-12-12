"""2026-12-12: bir marta topshirish, o'qituvchi AI izohini tahrirlashi va "O'qituvchiga yozish" (shaxsiy chat)."""
from apps.chat.models import ChatRoom, Message

from .models import Submission
from .tests_hardening import HomeworkBase


def ai_result():
    return {
        'overall_score': 80, 'grade': 'Good', 'feedback': 'Umumiy izoh',
        'questions': [
            {'question_number': 1, 'analysis': 'AI tahlili', 'mistakes': ['xato 1'], 'suggestions': [], 'score': 100},
            {'question_number': 2, 'analysis': 'Ikkinchi', 'mistakes': [], 'suggestions': ['maslahat'], 'score': 60},
        ],
        'summary': {'strengths': ['kuchli'], 'weaknesses': ['zaif'], 'topics_to_review': [], 'recommendations': []},
    }


class SubmitOnceTests(HomeworkBase):
    def test_second_submission_is_refused_until_teacher_requests_resubmit(self):
        aid = self.assignment()
        first = self.submit(aid)
        self.assertEqual(first.status_code, 201, first.content)
        self.assertFalse(first.data['can_resubmit'])
        again = self.submit(aid)
        self.assertEqual(again.status_code, 400)
        self.assertIn('detail', again.json()['error']['details'])
        self.assertEqual(Submission.objects.count(), 1)

        detail = self.api(self.student).get(f'/api/v1/homework/assignments/{aid}/').data
        self.assertFalse(detail['can_submit'])
        row = next(r for r in self.api(self.student).get('/api/v1/homework/assignments/').data if r['id'] == aid)
        self.assertFalse(row['can_submit'])

        resp = self.api(self.teacher).post(
            f"/api/v1/homework/submissions/{first.data['id']}/request-resubmit/", {'comment': 'qayta'}, format='json')
        self.assertEqual(resp.status_code, 200)
        detail = self.api(self.student).get(f'/api/v1/homework/assignments/{aid}/').data
        self.assertTrue(detail['can_submit'])
        self.assertTrue(detail['submissions'][0]['can_resubmit'])

        second = self.submit(aid)
        self.assertEqual(second.status_code, 201, second.content)
        detail = self.api(self.student).get(f'/api/v1/homework/assignments/{aid}/').data
        self.assertFalse(detail['can_submit'])
        self.assertFalse(any(s['can_resubmit'] for s in detail['submissions']))  # eski "so'ralgan" qator ham endi yonmaydi
        self.assertEqual(self.submit(aid).status_code, 400)

    def test_never_submitted_can_submit(self):
        aid = self.assignment()
        self.assertTrue(self.api(self.student).get(f'/api/v1/homework/assignments/{aid}/').data['can_submit'])

    def test_technical_error_allows_a_new_submission(self):
        aid = self.assignment()
        self.submit(aid)
        Submission.objects.update(status=Submission.Status.ERROR)
        self.assertEqual(self.submit(aid).status_code, 201)


class EditResultTests(HomeworkBase):
    def setUp(self):
        super().setUp()
        self.aid = self.assignment()
        self.sid = self.submit(self.aid).data['id']
        Submission.objects.filter(pk=self.sid).update(result=ai_result(), ai_result=ai_result())

    def patch(self, payload, user=None):
        return self.api(user or self.teacher).patch(
            f'/api/v1/homework/submissions/{self.sid}/result/', payload, format='json')

    def test_teacher_edits_only_given_fields_and_ai_original_is_kept(self):
        resp = self.patch({
            'feedback': '  Yangi izoh ',
            'questions': [{'question_number': 2, 'analysis': "O'qituvchi tahlili", 'mistakes': ['a', '', 'b']}],
            'summary': {'weaknesses': ['yangi zaif tomon']},
        })
        self.assertEqual(resp.status_code, 200, resp.content)
        s = Submission.objects.get(pk=self.sid)
        self.assertEqual(s.result['feedback'], 'Yangi izoh')
        self.assertEqual(s.result['questions'][0]['analysis'], 'AI tahlili')  # tegilmagan savol
        self.assertEqual(s.result['questions'][1]['analysis'], "O'qituvchi tahlili")
        self.assertEqual(s.result['questions'][1]['mistakes'], ['a', 'b'])
        self.assertEqual(s.result['questions'][1]['suggestions'], ['maslahat'])
        self.assertEqual(s.result['questions'][1]['score'], 60)  # ball o'zgarmaydi
        self.assertEqual(s.result['summary'], {**ai_result()['summary'], 'weaknesses': ['yangi zaif tomon']})
        self.assertTrue(s.result['edited_by_teacher'])
        self.assertEqual(s.ai_result, ai_result())
        self.assertEqual(s.status, Submission.Status.PENDING_REVIEW)

    def test_validation(self):
        self.assertEqual(self.patch({}).status_code, 400)
        self.assertEqual(self.patch({'questions': [{'question_number': 9, 'analysis': 'x'}]}).status_code, 400)
        self.assertEqual(self.patch({'questions': [{'analysis': 'x'}]}).status_code, 400)
        self.assertEqual(self.patch({'questions': [{'question_number': 1, 'mistakes': 'matn'}]}).status_code, 400)
        self.assertEqual(self.patch({'summary': ['x']}).status_code, 400)
        self.assertEqual(self.patch({'feedback': 5}).status_code, 400)

    def test_only_course_teacher_and_not_while_checking(self):
        self.assertEqual(self.patch({'feedback': 'x'}, user=self.student).status_code, 403)
        Submission.objects.filter(pk=self.sid).update(status=Submission.Status.CHECKING)
        self.assertEqual(self.patch({'feedback': 'x'}).status_code, 400)

    def test_done_submission_can_be_edited_and_student_sees_it(self):
        self.assertEqual(self.review(self.sid, {'grade': 4}).status_code, 200)
        self.assertEqual(self.patch({'feedback': 'Tuzatildi'}).status_code, 200)
        data = self.api(self.student).get(f'/api/v1/homework/submissions/{self.sid}/').data
        self.assertEqual(data['result']['feedback'], 'Tuzatildi')


class AskTeacherTests(HomeworkBase):
    def setUp(self):
        super().setUp()
        self.aid = self.assignment()
        self.sid = self.submit(self.aid).data['id']

    def ask(self, text='Nega 4 qo\'yildi?', user=None):
        return self.api(user or self.student).post(
            f'/api/v1/homework/submissions/{self.sid}/ask-teacher/', {'text': text}, format='json')

    def test_message_goes_to_private_chat_with_assignment(self):
        self.review(self.sid, {'grade': 4})
        resp = self.ask()
        self.assertEqual(resp.status_code, 201, resp.content)
        room = ChatRoom.objects.get(pk=resp.data['room_id'])
        self.assertEqual(room.kind, ChatRoom.Kind.DIRECT)
        self.assertEqual((room.teacher_id, room.student_id), (self.teacher.id, self.student.id))
        self.assertEqual(room.direct_status, ChatRoom.DirectStatus.ACTIVE)
        msg = Message.objects.get(room=room)
        self.assertEqual(str(msg.assignment_id), self.aid)
        self.assertIn('Kvadrat tenglamalar', msg.text)
        self.assertIn('4', msg.text.splitlines()[0])
        self.assertIn("Nega 4 qo'yildi?", msg.text)
        self.assertEqual(resp.data['message']['assignment']['id'], self.aid)
        self.assertFalse(Message.objects.filter(room__kind=ChatRoom.Kind.COURSE, sender=self.student).exists())
        # ikkinchi savol o'sha chatga
        self.assertEqual(self.ask('Yana savol').data['room_id'], resp.data['room_id'])

    def test_pending_request_is_opened_and_blocked_chat_refused(self):
        room = ChatRoom.objects.create(
            kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student,
            direct_status=ChatRoom.DirectStatus.PENDING)
        self.assertEqual(self.ask().status_code, 201)
        room.refresh_from_db()
        self.assertEqual(room.direct_status, ChatRoom.DirectStatus.ACTIVE)
        ChatRoom.objects.filter(pk=room.pk).update(direct_status=ChatRoom.DirectStatus.BLOCKED)
        self.assertEqual(self.ask().status_code, 403)

    def test_only_own_submission_and_text_required(self):
        self.assertEqual(self.ask(text='  ').status_code, 400)
        self.assertEqual(self.ask(user=self.teacher).status_code, 403)
        self.assertEqual(self.ask(user=self.parent).status_code, 403)
