"""Muddati o'tgan vazifani e'lon qilib bo'lmaydi (yaratish, qoralamani e'lon qilish, bazadan berish)."""
from datetime import timedelta

from django.utils import timezone

from . import tests
from .models import Assignment


class PastDueTests(tests.HomeworkTests):
    def past(self):
        return (timezone.now() - timedelta(hours=5)).isoformat()

    def future(self):
        return (timezone.now() + timedelta(days=1)).isoformat()

    def url(self, a_id):
        return f'/api/v1/homework/assignments/{a_id}/'

    def test_cannot_create_published_with_past_due(self):
        r = self.create_assignment(due_at=self.past())
        self.assertEqual(r.status_code, 400, r.data)
        self.assertIn('due_at', r.data['error']['details'])
        self.assertFalse(Assignment.objects.exists())

    def test_draft_keeps_past_due_but_cannot_be_published_with_it(self):
        r = self.create_assignment(due_at=self.past(), status='draft')
        self.assertEqual(r.status_code, 201, r.data)
        published = self.api(self.teacher).patch(self.url(r.data['id']), {'status': 'active'}, format='json')
        self.assertEqual(published.status_code, 400, published.data)
        self.assertEqual(Assignment.objects.get().status, 'draft')
        fixed = self.api(self.teacher).patch(self.url(r.data['id']), {'status': 'active', 'due_at': self.future()}, format='json')
        self.assertEqual(fixed.status_code, 200, fixed.data)

    def test_published_assignment_can_still_be_edited_after_due(self):
        a_id = self.create_assignment(due_at=self.future()).data['id']
        Assignment.objects.filter(pk=a_id).update(due_at=timezone.now() - timedelta(days=1))
        r = self.api(self.teacher).patch(self.url(a_id), {'title': 'Yangi nom'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)

    def test_small_clock_skew_is_allowed(self):
        r = self.create_assignment(due_at=(timezone.now() - timedelta(seconds=20)).isoformat())
        self.assertEqual(r.status_code, 201, r.data)


# meros qilib olingan testlar bu faylda qayta yurmasin
for _name in [n for n in dir(tests.HomeworkTests) if n.startswith('test_')]:
    setattr(PastDueTests, _name, None)
