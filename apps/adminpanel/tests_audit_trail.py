"""Admin panel: tarif va obuna amallari audit jurnaliga tushadi, uzun matnlar jim qirqilmaydi (2026-12-22)."""
from apps.core.models import AuditLog
from apps.notifications.models import Notification
from apps.support.models import SupportMessage, SupportTicket

from . import services
from .models import Plan
from .tests import Base


class AuditTrailTests(Base):
    def last(self, action):
        row = AuditLog.objects.filter(action=action).order_by('-created_at').first()
        self.assertIsNotNone(row, action)
        self.assertEqual(row.actor_id, self.admin.pk)
        return row.meta

    def test_subscription_changes_are_recorded_with_the_admin(self):
        def post(action, data):
            response = self.post(f'/teachers/{self.teacher.pk}/{action}', data)
            self.assertEqual(response.status_code, 200, response.content)

        post('extend-trial', {'days': 5})
        self.assertEqual(self.last('subscription.extend_trial')['days'], 5)
        post('move-plan', {'planId': 'pro', 'months': 3})
        meta = self.last('subscription.move_plan')
        self.assertEqual((meta['from'], meta['to'], meta['months']), ('demo', 'pro', 3))
        post('extend-subscription', {'months': 1})
        self.assertEqual(self.last('subscription.extend')['months'], 1)

    def test_price_changes_are_recorded_with_old_and_new_values(self):
        plan = Plan.objects.get(key='pro')
        old = plan.price_monthly
        services.update_plans({'pro': {'priceMonthly': old + 1}}, admin=self.admin)
        self.assertEqual(self.last('plan.update')['pro']['price_monthly'], [old, old + 1])

    def test_unchanged_plans_leave_no_record(self):
        plan = Plan.objects.get(key='pro')
        services.update_plans({'pro': {'priceMonthly': plan.price_monthly}}, admin=self.admin)
        self.assertFalse(AuditLog.objects.filter(action='plan.update').exists())


class LongTextTests(Base):
    def test_a_too_long_ticket_reply_is_refused_not_cut(self):
        ticket = SupportTicket.objects.create(user=self.student, subject='Savol', number=901)
        response = self.post(f'/support/tickets/{ticket.pk}/replies', {'text': 'a' * 5001})
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(SupportMessage.objects.filter(ticket=ticket).exists())

    def test_a_too_long_announcement_is_refused(self):
        response = self.post('/announcements', {'audience': {'kind': 'all'}, 'text': 'a' * 5001})
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(Notification.objects.filter(kind='admin_announcement').exists())


class DemoTeacherPhoneTests(Base):
    body = {'name': 'Ali Valiyev', 'subject': 'Fizika', 'trialDays': 7}

    def test_a_phone_of_a_wrong_type_is_refused_not_crashed(self):
        for phone in (44444444, True, ['+998901112233'], {'a': 1}):
            response = self.post('/demo-teachers', {**self.body, 'phone': phone})
            self.assertEqual(response.status_code, 400, phone)
            self.assertIn('phone', response.json()['error']['details'])

    def test_a_phone_sent_as_a_number_is_accepted(self):
        response = self.post('/demo-teachers', {**self.body, 'phone': 998901112233})
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['phone'], '+998901112233')
