"""Qisman o'chirish (`/replace/`): birovning chizig'ini o'chirish mumkin, qayta yozish mumkin emas; har amal iz qoldiradi."""
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import AuditLog
from apps.lessons.models import Course, Enrollment, Lesson

from .models import BoardErase, BoardGrant, BoardSheet

LINE = {'points': [[10, 10], [100, 10], [200, 10], [300, 10]], 'color': '#ff0000', 'width': 4}


class ReplaceStrokeTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='rp_t', password='x', role=User.Role.TEACHER)
        self.student = User.objects.create_user(username='rp_s', password='x', role=User.Role.STUDENT)
        course = Course.objects.create(teacher=self.teacher, title='Algebra')
        Enrollment.objects.create(course=course, student=self.student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(course=course, starts_at=timezone.now(), status='live')
        BoardGrant.objects.create(lesson=self.lesson, student=self.student)
        self.client = APIClient()

    def post(self, user, tail, data):
        self.client.force_authenticate(user)
        return self.client.post(f'/api/v1/board/{self.lesson.id}/{tail}/', data, format='json')

    def draw(self, user, stroke=LINE):
        return self.post(user, 'stroke', {'sheet': 0, 'stroke': stroke}).data['id']

    def replace(self, user, stroke_id, pieces):
        return self.post(user, 'replace', {'sheet': 0, 'stroke_id': stroke_id, 'pieces': pieces})

    def strokes(self):
        return BoardSheet.objects.get(lesson=self.lesson, index=0).strokes

    def test_a_student_can_cut_the_teachers_line_but_not_restyle_it(self):
        stroke_id = self.draw(self.teacher)
        r = self.replace(self.student, stroke_id, [
            {'points': [[10, 10], [80, 10]], 'color': '#000000', 'width': 24},
            {'points': [[150, 10], [200, 10], [300, 10]]},
        ])
        self.assertEqual(r.status_code, 200)
        self.assertEqual([(s['color'], s['width']) for s in self.strokes()], [('#ff0000', 4)] * 2)
        self.assertEqual(self.strokes()[0]['by_id'], str(self.teacher.id))
        entry = AuditLog.objects.get(action='board.replace')
        self.assertEqual((entry.actor, entry.meta['pieces']), (self.student, 2))
        self.assertFalse(BoardErase.objects.exists())

    def test_a_student_cannot_draw_something_else_in_the_teachers_name(self):
        stroke_id = self.draw(self.teacher)
        for points in ([[10, 10], [100, 400]], [[500, 500], [600, 600]]):
            self.assertEqual(self.replace(self.student, stroke_id, [{'points': points}]).status_code, 403)
        self.assertEqual(self.strokes()[0]['id'], stroke_id)
        self.assertFalse(AuditLog.objects.filter(action='board.replace').exists())

    def test_a_student_cannot_draw_a_shortcut_across_a_bent_line(self):
        stroke_id = self.draw(self.teacher, {'points': [[10, 10], [200, 10], [200, 200]], 'color': '#ff0000', 'width': 4})
        r = self.replace(self.student, stroke_id, [{'points': [[10, 10], [200, 200]]}])
        self.assertEqual(r.status_code, 403)

    def test_removing_the_whole_line_goes_into_the_erase_journal(self):
        stroke_id = self.draw(self.teacher)
        self.assertEqual(self.replace(self.student, stroke_id, []).status_code, 200)
        self.assertEqual(self.strokes(), [])
        entry = BoardErase.objects.get()
        self.assertEqual((entry.user, entry.stroke_ids), (self.student, [stroke_id]))

    def test_the_author_and_the_teacher_are_not_restricted(self):
        mine = self.draw(self.student)
        moved = [{'points': [[500, 500], [600, 600]], 'color': '#00ff00', 'width': 8}]
        self.assertEqual(self.replace(self.student, mine, moved).status_code, 200)
        theirs = self.strokes()[0]['id']
        self.assertEqual(self.replace(self.teacher, theirs, moved).status_code, 200)
