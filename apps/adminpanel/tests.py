"""Admin panel API (`/api/admin/v1`): tariflar, obunalar, bildirishnomalar, o'qituvchilar, murojaatlar, shikoyatlar, e'lonlar."""
from datetime import date, timedelta
from unittest import mock

from django.core import mail  # noqa: F401
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.chat.models import ChatRoom, Message, SpamReport
from apps.lessons.models import Attendance, Course, Enrollment, Lesson, LessonRating
from apps.notifications.models import Notification, NotificationRecipient
from apps.support.models import SupportMessage, SupportTicket

from . import services
from .models import Plan, TeacherSubscription

P = '/api/admin/v1'


def make(username, role, **extra):
    return User.objects.create_user(username=username, password='x', role=role, **extra)


class Base(APITestCase):
    def setUp(self):
        self.admin = make('ap_admin', 'admin', first_name='Bosh', last_name='Admin')
        self.teacher = make('ap_t1', 'teacher', first_name='Aziza', last_name='Karimova', subject='Ingliz tili', phone='+998901110001')
        self.student = make('ap_s1', 'student', first_name='Jasur', last_name='Aliyev')
        self.client.force_authenticate(self.admin)

    def get(self, path, **kw):
        return self.client.get(f'{P}{path}', **kw)

    def post(self, path, data=None):
        return self.client.post(f'{P}{path}', data or {}, format='json')

    def give_courses(self, teacher=None, groups=1, students=1):
        teacher = teacher or self.teacher
        made = []
        for i in range(groups):
            course = Course.objects.create(teacher=teacher, title=f'Guruh {teacher.username}-{i}')
            for j in range(students):
                s = make(f'st_{teacher.username}_{i}_{j}', 'student')
                Enrollment.objects.create(
                    course=course, student=s, status='approved', joined_at=timezone.now() - timedelta(days=365))
            made.append(course)
        return made

    def finished_lesson(self, course, minutes=60, ago_days=1, cancelled=False):
        return Lesson.objects.create(course=course, title='D', starts_at=timezone.now() - timedelta(days=ago_days), duration_min=minutes,
                                     status='cancelled' if cancelled else 'finished')

    def sub(self, teacher=None):
        return services.ensure_subscription(teacher or self.teacher)


class AccessTests(Base):
    def test_only_admins_get_in(self):
        self.client.force_authenticate(self.student)
        self.assertEqual(self.get('/badges').status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.get('/badges').status_code, 401)

    def test_me_and_badges(self):
        self.assertEqual(self.get('/me').json(), {'id': str(self.admin.pk), 'name': 'Bosh Admin', 'avatarUrl': None, 'role': 'Admin'})
        make('ap_super', 'super_admin')
        self.client.force_authenticate(User.objects.get(username='ap_super'))
        self.assertEqual(self.get('/me').json()['role'], 'Super admin')
        self.assertEqual(self.get('/badges').json(), {'pendingApplicants': 0, 'openTickets': 0, 'newComplaints': 0})


class PlanLogicTests(Base):
    def test_seed_plans_match_the_spec(self):
        plans = {p['id']: p for p in self.get('/plans/overview').json()['plans']}
        self.assertEqual(list(plans), ['start', 'pro', 'business', 'demo'])
        self.assertEqual((plans['start']['priceMonthly'], plans['start']['limits']), (15, {'maxStudents': 70, 'maxGroups': 3, 'groupSize': 30}))
        self.assertEqual(plans['business']['limits'], {'maxStudents': None, 'maxGroups': None, 'groupSize': 45})
        self.assertEqual((plans['demo']['priceMonthly'], plans['demo']['trialDays']), (0, 7))
        self.assertIsNone(plans['pro']['trialDays'])

    def test_add_months_clamps_to_month_end(self):
        self.assertEqual(services.add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(services.add_months(date(2026, 11, 30), 3), date(2027, 2, 28))
        self.assertEqual(services.add_months(date(2026, 12, 15), 6), date(2027, 6, 15))

    def test_recommended_plan_is_cheapest_that_fits(self):
        self.assertEqual(services.recommended_plan(60, 2), 'start')
        self.assertEqual(services.recommended_plan(71, 2), 'pro')
        self.assertEqual(services.recommended_plan(60, 5), 'pro')
        self.assertEqual(services.recommended_plan(160, 2), 'business')
        self.assertEqual(services.recommended_plan(900, 40), 'business')

    def test_existing_teachers_start_on_demo_with_trial_from_join_date(self):
        sub = self.sub()
        self.assertEqual(sub.plan.key, 'demo')
        self.assertEqual(sub.trial_ends_at, sub.trial_started_at + timedelta(days=7))

    def test_move_plan_rules(self):
        self.sub()
        r = self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'pro', 'months': 3})
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        today = timezone.localdate()
        self.assertEqual(body['teacher']['planId'], 'pro')
        self.assertEqual(body['teacher']['activeUntil'], services.add_months(today, 3).isoformat())
        self.assertIsNone(body['teacher']['trialEndsAt'])
        self.assertEqual(body['plan']['id'], 'pro')
        sub = TeacherSubscription.objects.get(teacher=self.teacher)
        self.assertEqual((sub.months_paid, sub.total_paid, sub.trial_ends_at), (3, 90, None))
        self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'start', 'months': 1})
        sub.refresh_from_db()
        self.assertEqual((sub.months_paid, sub.total_paid, sub.plan.key), (4, 105, 'start'))
        for bad in ({'planId': 'demo', 'months': 1}, {'planId': 'pro', 'months': 2}, {'planId': 'x', 'months': 1}):
            self.assertEqual(self.post(f'/teachers/{self.teacher.pk}/move-plan', bad).status_code, 400)

    def test_extend_trial_rules(self):
        sub = self.sub()
        today = timezone.localdate()
        sub.trial_ends_at = today + timedelta(days=2)
        sub.save()
        r = self.post(f'/teachers/{self.teacher.pk}/extend-trial', {'days': 7})
        self.assertEqual(r.json()['trialEndsAt'], (today + timedelta(days=9)).isoformat())  # tugamagan: eski sanaga qo'shiladi
        sub.trial_ends_at = today - timedelta(days=10)
        sub.save()
        r = self.post(f'/teachers/{self.teacher.pk}/extend-trial', {'days': 7})
        self.assertEqual(r.json()['trialEndsAt'], (today + timedelta(days=7)).isoformat())  # tugagan: bugundan
        self.assertEqual(r.json()['trialDaysLeft'], 7)
        self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'start', 'months': 1})
        r = self.post(f'/teachers/{self.teacher.pk}/extend-trial', {'days': 7})
        self.assertEqual((r.status_code, r.json()['error']['message']), (409, 'Faqat demo muddatini uzaytirish mumkin.'))
        self.assertEqual(self.post(f'/teachers/{self.teacher.pk}/extend-trial', {'days': 0}).status_code, 400)

    def test_extend_subscription_rules(self):
        url = f'/teachers/{self.teacher.pk}/extend-subscription'
        today = timezone.localdate()
        self.assertEqual(self.post(url, {'months': 1}).status_code, 409)  # demo o'qituvchi
        self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'pro', 'months': 1})  # $30, bugundan +1 oy
        sub = TeacherSubscription.objects.get(teacher=self.teacher)
        first_end = sub.paid_until
        # muddat tugamagan: eski tugash sanasiga qo'shiladi, tarif o'zgarmaydi
        r = self.post(url, {'months': 3})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()['planId'], r.json()['activeUntil']), ('pro', services.add_months(first_end, 3).isoformat()))
        sub.refresh_from_db()
        self.assertEqual((sub.months_paid, sub.total_paid, sub.plan.key), (4, 120, 'pro'))
        self.assertEqual(sub.plan.payments.filter(teacher=self.teacher).count(), 2)
        # muddat tugagan (kechikkan): bugundan hisoblanadi
        sub.paid_until = today - timedelta(days=20)
        sub.save()
        r = self.post(url, {'months': 1})
        self.assertEqual(r.json()['activeUntil'], services.add_months(today, 1).isoformat())
        for bad in ({'months': 2}, {'months': 0}, {'months': '1'}, {'months': True}, {}):
            self.assertEqual(self.post(url, bad).status_code, 400, bad)

    def test_put_plans_updates_and_validates(self):
        ok = self.client.put(f'{P}/plans', {'start': {'priceMonthly': 20, 'trialDays': None, 'limits': {'maxStudents': 80, 'maxGroups': None, 'groupSize': 30}},
                                            'demo': {'priceMonthly': 0, 'trialDays': 14, 'limits': {'maxStudents': 15, 'maxGroups': 1, 'groupSize': 15}}}, format='json')
        self.assertEqual(ok.status_code, 204, ok.content)
        plans = {p['id']: p for p in self.get('/plans/overview').json()['plans']}
        self.assertEqual((plans['start']['priceMonthly'], plans['start']['limits']['maxStudents'], plans['start']['limits']['maxGroups']), (20, 80, None))
        self.assertEqual(plans['demo']['trialDays'], 14)
        for bad in ({'start': {'priceMonthly': -1, 'trialDays': None, 'limits': {}}}, {'start': {'priceMonthly': 5, 'trialDays': 3, 'limits': {}}},
                    {'demo': {'priceMonthly': 0, 'trialDays': None, 'limits': {}}}, {'start': {'priceMonthly': 5, 'trialDays': None, 'limits': {'maxGroups': 0}}},
                    {'zzz': {}}):
            self.assertEqual(self.client.put(f'{P}/plans', bad, format='json').status_code, 400, bad)

    def test_overview_summary_and_stats(self):
        course = self.give_courses(students=3)[0]
        self.finished_lesson(course, 90)
        self.finished_lesson(course, 30)
        self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'pro', 'months': 1})
        data = self.get('/plans/overview').json()
        pro = next(p for p in data['plans'] if p['id'] == 'pro')
        self.assertEqual(pro['stats'], {'teacherCount': 1, 'activeGroups': 1, 'students': 3, 'hoursTaught': 2.0, 'revenueMonthly': 30,
                                        'activeTrials': 0, 'conversionRate': None})
        demo = next(p for p in data['plans'] if p['id'] == 'demo')
        self.assertEqual(demo['stats']['conversionRate'], 100.0)  # sinovdan o'tgan 1 ta pullik, qolgan demo yo'q
        self.assertEqual((data['summary']['mrr'], data['summary']['teachersTotal'], data['summary']['activeStudents']), (30, 1, 3))
        self.assertEqual(data['topTeachers'][0]['hoursTaught'], 2.0)

    def test_attention_rules(self):
        sub = self.sub()
        today = timezone.localdate()
        sub.trial_ends_at = today + timedelta(days=2)
        sub.save()
        item = self.get('/plans/overview').json()['attention'][0]
        self.assertEqual((item['kind'], item['status']), ('demo', {'label': '2 kun qoldi', 'tone': 'danger'}))
        sub.trial_ends_at = today + timedelta(days=5)
        sub.save()
        self.assertEqual(self.get('/plans/overview').json()['attention'][0]['status'], {'label': '5 kun qoldi', 'tone': 'demo'})
        sub.trial_ends_at = today - timedelta(days=1)
        sub.save()
        self.assertEqual(self.get('/plans/overview').json()['attention'][0]['status'], {'label': 'Muddati tugagan', 'tone': 'danger'})
        # pullik: guruh limiti to'lgan (start = 3 guruh) + to'lov muddati yaqin
        self.give_courses(groups=3)
        self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'start', 'months': 1})
        sub.refresh_from_db()
        sub.paid_until = today + timedelta(days=1)
        sub.save()
        kinds = {i['kind']: i for i in self.get('/plans/overview').json()['attention']}
        self.assertEqual(kinds['limit']['status'], {'label': '100% limit', 'tone': 'danger'})
        self.assertEqual(kinds['payment']['status'], {'label': '1 kun qoldi', 'tone': 'danger'})
        sub.paid_until = today - timedelta(days=2)
        sub.save()
        payment = next(i for i in self.get('/plans/overview').json()['attention'] if i['kind'] == 'payment')
        self.assertEqual(payment['status'], {'label': 'To‘lov kechikdi', 'tone': 'danger'})

    def test_teacher_subscription_detail_for_demo_and_paid(self):
        course = self.give_courses(students=2)[0]
        lesson = self.finished_lesson(course, 45)
        for s in Enrollment.objects.filter(course=course):
            Attendance.objects.create(lesson=lesson, student=s.student, joined_at=timezone.now())
        sub = self.sub()
        sub.trial_started_at = timezone.localdate() - timedelta(days=5)  # sinov darsdan oldin boshlangan
        sub.save()
        demo = self.get(f'/teachers/{self.teacher.pk}/subscription').json()
        self.assertEqual((demo['teacher']['planId'], demo['recommendedPlanId'], demo['activity']), ('demo', 'start', 'high'))
        self.assertEqual(demo['recentLessons'][0]['attended'], 2)
        self.assertIsNotNone(demo['trial'])
        self.assertIsNone(demo['subscription'])
        self.assertEqual(demo['groups'][0]['capacity'], 15)
        self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'pro', 'months': 6})
        paid = self.get(f'/teachers/{self.teacher.pk}/subscription').json()
        self.assertEqual(paid['recentLessons'], [])
        self.assertIsNone(paid['trial'])
        self.assertIsNone(paid['recommendedPlanId'])
        self.assertEqual((paid['subscription']['monthsPaid'], paid['subscription']['totalPaid']), (6, 180))
        self.assertEqual(self.get(f'/teachers/{make("ap_x", "student").pk}/subscription').status_code, 404)

    def test_plan_teachers_list(self):
        self.sub()
        rows = self.get('/plans/demo/teachers').json()
        self.assertEqual([r['id'] for r in rows], [str(self.teacher.pk)])
        self.assertEqual(rows[0]['phone'], '+998901110001')
        self.assertEqual(self.get('/plans/zzz/teachers').status_code, 404)


class DemoTeacherTests(Base):
    def test_create_demo_teacher_sends_sms_and_blocks_duplicates(self):
        body = {'name': 'Dostonbek Aliyev', 'phone': '90 123 45 67', 'subject': 'Matematika', 'trialDays': 14, 'source': 'telegram', 'sendSms': True}
        with mock.patch('apps.core.sms.send_sms') as sms:
            r = self.post('/demo-teachers', body)
        self.assertEqual(r.status_code, 201, r.content)
        data = r.json()
        self.assertEqual((data['planId'], data['phone'], data['trialDaysLeft']), ('demo', '+998901234567', 14))
        teacher = User.objects.get(pk=data['id'])
        self.assertEqual((teacher.role, teacher.is_approved, teacher.must_change_password), ('teacher', True, True))
        self.assertEqual(TeacherSubscription.objects.get(teacher=teacher).source, 'telegram')
        sms.assert_called_once()
        self.assertIn(teacher.username, sms.call_args.args[1])
        again = self.post('/demo-teachers', {**body, 'name': 'Boshqa Odam'})
        self.assertEqual((again.status_code, again.json()['error']['message']), (409, 'Bu telefon raqami band.'))
        with mock.patch('apps.core.sms.send_sms') as sms2:
            self.post('/demo-teachers', {**body, 'phone': '+998907777777', 'sendSms': False})
        sms2.assert_not_called()
        for bad in ({'name': 'Ab'}, {'phone': '123'}, {'subject': 'x'}, {'trialDays': 0}):
            self.assertEqual(self.post('/demo-teachers', {**body, 'phone': '+998909999999', **bad}).status_code, 400, bad)

    def test_the_admin_learns_that_the_sms_did_not_go(self):
        body = {'name': 'Dostonbek Aliyev', 'phone': '+998901112233', 'subject': 'Matematika', 'trialDays': 14, 'sendSms': True}
        with mock.patch('apps.core.sms.send_sms', side_effect=RuntimeError('provider down')), self.assertLogs('apps', 'ERROR'):
            r = self.post('/demo-teachers', body)
        self.assertEqual((r.status_code, r.json()['smsSent']), (201, False))
        # SMS ketmadi — login va parol javobda (bir marta), ular bilan haqiqatan kirsa bo'ladi
        creds = r.json()['credentials']
        self.assertEqual(r['Cache-Control'], 'no-store')
        self.assertTrue(User.objects.get(username=creds['username']).check_password(creds['password']))
        with mock.patch('apps.core.sms.send_sms'):
            sent = self.post('/demo-teachers', {**body, 'phone': '+998901112244'}).json()
        self.assertEqual((sent['smsSent'], sent['credentials']), (True, None))  # SMS'da ketdi — javobda yo'q
        silent = self.post('/demo-teachers', {**body, 'phone': '+998901112255', 'sendSms': False}).json()
        self.assertIsNone(silent['smsSent'])
        self.assertEqual(sorted(silent['credentials']), ['password', 'username'])

    def test_payment_reminder_notifies_the_teacher(self):
        self.sub()
        r = self.post(f'/teachers/{self.teacher.pk}/payment-reminder')
        self.assertEqual(r.status_code, 204)
        self.assertTrue(NotificationRecipient.objects.filter(user=self.teacher, notification__kind='payment_reminder').exists())


class NotificationTests(Base):
    def setUp(self):
        super().setUp()
        self.today = timezone.localdate()

    def feed(self):
        return self.get('/notifications').json()

    def test_demo_thresholds_and_expired(self):
        sub = self.sub()
        sub.trial_ends_at = self.today + timedelta(days=4)
        sub.save()
        ids = [i['id'] for i in self.feed()['items']]
        self.assertEqual(ids, [f'demo-{self.teacher.pk}-{sub.trial_ends_at}-5'])
        sub.trial_ends_at = self.today + timedelta(days=1)
        sub.save()
        self.assertEqual(sorted(i['id'][-1] for i in self.feed()['items']), ['2', '5'])
        sub.trial_ends_at = self.today - timedelta(days=3)
        sub.save()
        items = self.feed()['items']
        self.assertTrue(any(i['expired'] and i['status'] == {'label': 'Tugagan', 'tone': None} for i in items))
        self.assertTrue(all(i['action'] == 'convert' and i['targetPlanId'] == 'start' for i in items))

    def test_payment_and_limit(self):
        self.give_courses(groups=3)
        self.post(f'/teachers/{self.teacher.pk}/move-plan', {'planId': 'start', 'months': 1})
        sub = TeacherSubscription.objects.get(teacher=self.teacher)
        sub.paid_until = self.today + timedelta(days=6)
        sub.save()
        items = {i['kind']: i for i in self.feed()['items']}
        self.assertEqual(items['payment']['action'], 'extend')
        self.assertEqual(items['payment']['id'], f'payment-{self.teacher.pk}-{sub.paid_until}-7')
        self.assertEqual((items['limit']['action'], items['limit']['targetPlanId']), ('upgrade', 'pro'))
        sub.paid_until = self.today + timedelta(days=3)
        sub.save()
        self.assertEqual(sorted(i['id'][-1] for i in self.feed()['items'] if i['kind'] == 'payment'), ['3', '7'])

    def test_read_marks_are_per_admin_and_stable(self):
        sub = self.sub()
        sub.trial_ends_at = self.today + timedelta(days=1)
        sub.save()
        feed = self.feed()
        self.assertEqual(feed['unreadCount'], 2)
        self.assertEqual(self.post('/notifications/read', {'ids': [feed['items'][0]['id']]}).status_code, 204)
        again = self.feed()
        self.assertEqual(again['unreadCount'], 1)
        self.assertEqual([i['read'] for i in again['items']].count(True), 1)
        other = make('ap_admin2', 'admin')
        self.client.force_authenticate(other)
        self.assertEqual(self.feed()['unreadCount'], 2)
        self.assertEqual(self.post('/notifications/read', {'ids': 'x'}).status_code, 400)


class TeacherSectionTests(Base):
    def test_roster_applicants_and_approve(self):
        applicant = make('ap_new', 'teacher', first_name='Dostonbek', last_name='J', subject='Fizika', is_approved=False)
        data = self.get('/teachers/roster').json()
        self.assertEqual([a['username'] for a in data['applicants']], ['ap_new'])
        self.assertEqual([t['username'] for t in data['teachers']], ['ap_t1'])
        self.assertEqual(self.get('/badges').json()['pendingApplicants'], 1)
        stats = self.get(f'/teachers/{applicant.pk}/stats').json()
        self.assertEqual((stats['students'], stats['lessonsDone'], stats['ratingAvg'], stats['reliability'], stats['distribution']), (0, 0, None, None, [0] * 5))
        r = self.post(f'/teacher-applicants/{applicant.pk}/approve')
        self.assertEqual(r.json(), {'name': 'Dostonbek J', 'username': 'ap_new'})
        applicant.refresh_from_db()
        self.assertTrue(applicant.is_approved)
        sub = TeacherSubscription.objects.get(teacher=applicant)
        self.assertEqual((sub.plan.key, sub.trial_ends_at), ('demo', timezone.localdate() + timedelta(days=7)))
        self.assertEqual(self.get('/teachers/roster').json()['applicants'], [])

    def test_roster_ratings_and_test_creation(self):
        course = self.give_courses()[0]
        lesson = self.finished_lesson(course)
        LessonRating.objects.create(lesson=lesson, student=self.student, stars=5, description='Zo‘r')
        row = next(t for t in self.get('/teachers/roster').json()['teachers'] if t['username'] == 'ap_t1')
        self.assertEqual((row['ratingAvg'], row['ratingCount'], row['courses'], row['lessons'], row['testCreation']), (5.0, 1, 1, 1, True))
        r = self.client.patch(f'{P}/teachers/{self.teacher.pk}/test-creation', {'enabled': False}, format='json')
        self.assertEqual(r.json(), {'name': 'Aziza Karimova', 'enabled': False})
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.can_create_tests)
        self.assertEqual(self.client.patch(f'{P}/teachers/{self.teacher.pk}/test-creation', {'enabled': 'yes'}, format='json').status_code, 400)

    def test_stats_reliability_and_comments(self):
        course = self.give_courses(students=2)[0]
        done = self.finished_lesson(course)
        self.finished_lesson(course)
        self.finished_lesson(course, cancelled=True)
        LessonRating.objects.create(lesson=done, student=self.student, stars=4, description='Yaxshi dars')
        s = self.get(f'/teachers/{self.teacher.pk}/stats').json()
        self.assertEqual((s['lessonsDone'], s['lessonsCancelled'], s['reliability'], s['students']), (2, 1, 66.7, 2))
        self.assertEqual((s['distribution'], s['comments']), ([0, 1, 0, 0, 0], [{'author': 'Jasur Aliyev', 'rating': 4, 'text': 'Yaxshi dars'}]))


class DashboardAndSystemTests(Base):
    def test_summary_and_trends_shapes(self):
        course = self.give_courses(students=2)[0]
        lesson = self.finished_lesson(course)
        LessonRating.objects.create(lesson=lesson, student=self.student, stars=5)
        summary = self.get('/dashboard/summary').json()
        self.assertEqual((summary['activeStudents'], summary['activeTeachers'], summary['activeCourses'], summary['avgRating'], summary['ratingCount']),
                         (2, 1, 1, 5.0, 1))
        self.assertEqual(summary['topCourses'][0]['studentCount'], 2)
        self.assertEqual(summary['topTeachers'][0]['lessonsThisMonth'], 1)
        for period, size in (('day', 14), ('week', 8), ('month', 12), ('year', 3)):
            t = self.get(f'/dashboard/trends?period={period}').json()
            self.assertEqual(t['period'], period)
            for key in ('labels', 'fullLabels', 'enrollments', 'lessonsCompleted', 'lessonsCancelled', 'quizAvgScore', 'attendanceRate'):
                self.assertEqual(len(t[key]), size, (period, key))
        self.assertEqual(sum(self.get('/dashboard/trends?period=day').json()['lessonsCompleted']), 1)
        self.assertEqual(self.get('/dashboard/trends?period=zzz').status_code, 400)

    def test_system_health_empty_and_with_data(self):
        self.assertEqual(self.get('/system/health').json()['server']['current'], None)
        from apps.monitoring.models import ResourceSample
        ResourceSample.objects.create(cpu_percent=12.5, memory_percent=40, memory_used_mb=4000, memory_total_mb=10000)
        health = self.get('/system/health').json()
        self.assertEqual(health['server']['current']['cpuPercent'], 12.5)
        self.assertTrue(health['server']['current']['createdAt'].endswith('+05:00'))
        self.assertEqual(health['videos'], {'totalVideos': 0, 'teachers': []})
        history = self.get('/system/server-history?hours=6').json()
        self.assertEqual((history['hours'], history['points'], history['avgCpuPercent'], history['peak']['cpuPercent']), (6, 1, 12.5, 12.5))
        self.assertEqual(self.get('/system/server-history?hours=5').json()['hours'], 24)
        ch = self.get('/system/client-health?hours=72').json()
        self.assertEqual((ch['hours'], ch['total'], ch['users']), (72, 0, []))
        self.assertIn('reportIntervalSeconds', ch)


class SupportTests(Base):
    def ticket(self):
        t = SupportTicket.objects.create(user=self.student, subject='Kira olmayapman', number=1042)
        SupportMessage.objects.create(ticket=t, author=self.student, body='Parol ishlamayapti')
        return t

    def test_list_reply_close(self):
        t = self.ticket()
        row = self.get('/support/tickets').json()[0]
        self.assertEqual((row['number'], row['status'], row['preview'], row['requester']['role']), (1042, 'open', 'Parol ishlamayapti', 'student'))
        self.assertEqual(row['messages'][0]['from'], 'user')
        self.assertEqual(self.get('/badges').json()['openTickets'], 1)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.post(f'/support/tickets/{t.pk}/replies', {'text': 'Parolni tiklang'})
        self.assertEqual((r.status_code, r.json()['status'], r.json()['messages'][-1]['from']), (200, 'answered', 'support'))
        note = Notification.objects.get(kind='support_reply')
        self.assertEqual(note.data['title'], 'Murojaat #1042 ga javob keldi')
        self.assertEqual(self.post(f'/support/tickets/{t.pk}/replies', {'text': ' '}).status_code, 400)
        closed = self.post(f'/support/tickets/{t.pk}/close').json()
        self.assertEqual((closed['status'], closed['closedAt']), ('closed', timezone.localdate().isoformat()))
        again = self.post(f'/support/tickets/{t.pk}/replies', {'text': 'yana'})
        self.assertEqual((again.status_code, again.json()['error']['message']), (409, 'Yopilgan murojaatga javob yuborib bo‘lmaydi.'))


class ComplaintTests(Base):
    def setUp(self):
        super().setUp()
        self.room = ChatRoom.objects.create(kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student, direct_status='spam')
        self.report = SpamReport.objects.create(
            reporter=self.teacher, reported=self.student, room=self.room, reason='advertising', room_status_before='active',
            evidence=[{'author': 'reported', 'text': 'Reklama!', 'at': timezone.now().isoformat()},
                      {'author': 'reporter', 'text': 'To‘xtating', 'at': timezone.now().isoformat()}])

    def test_list_shape_and_decisions(self):
        row = self.get('/complaints').json()[0]
        self.assertEqual((row['status'], row['reason'], row['accused']['username'], row['reporter']['username']), ('new', 'spam', 'ap_s1', 'ap_t1'))
        self.assertEqual([m['author'] for m in row['messages']], ['accused', 'reporter'])
        self.assertRegex(row['messages'][0]['time'], r'^\d\d:\d\d$')
        self.assertEqual(self.get('/badges').json()['newComplaints'], 1)
        r = self.post(f'/complaints/{self.report.pk}/approve')
        self.assertEqual((r.json()['status'], r.json()['resolvedAt']), ('approved', timezone.localdate().isoformat()))
        self.room.refresh_from_db()
        self.assertEqual(self.room.direct_status, 'spam')  # tasdiqlansa chat bloklangan qoladi
        again = self.post(f'/complaints/{self.report.pk}/reject')
        self.assertEqual((again.status_code, again.json()['error']['message']), (409, 'Bu shikoyat bo‘yicha qaror allaqachon qabul qilingan.'))

    def test_reject_reopens_the_chat(self):
        self.assertEqual(self.post(f'/complaints/{self.report.pk}/reject').json()['status'], 'rejected')
        self.room.refresh_from_db()
        self.assertEqual(self.room.direct_status, 'active')

    def test_evidence_is_snapshotted_when_a_report_is_made(self):
        from apps.chat import spam

        for i in range(7):
            Message.objects.create(room=self.room, sender=self.student if i % 2 else self.teacher, text=f'xabar {i}')
        rows = spam.snapshot_messages(self.room, self.teacher.pk)
        self.assertEqual([r['text'] for r in rows], [f'xabar {i}' for i in range(2, 7)])
        self.assertEqual(rows[-1]['author'], 'reporter')
        # eski shikoyat (dalilsiz) joriy suhbatdan oladi
        legacy = SpamReport.objects.create(reporter=self.teacher, reported=self.student, room=self.room, reason='other')
        self.assertEqual(len(next(c for c in self.get('/complaints').json() if c['id'] == str(legacy.pk))['messages']), 5)


class AnnouncementTests(Base):
    def test_send_to_all_and_one_user_with_readers(self):
        outsider_parent = make('ap_par', 'parent')
        with self.captureOnCommitCallbacks(execute=True):
            r = self.post('/announcements', {'audience': {'kind': 'all'}, 'text': 'Texnik ishlar bo‘ladi'})
        self.assertEqual(r.status_code, 201, r.content)
        item = r.json()
        self.assertEqual((item['audience'], item['audienceSize'], item['readCount'], item['readAt']), ({'kind': 'all'}, 2, 0, None))  # o'qituvchi + o'quvchi
        self.assertFalse(NotificationRecipient.objects.filter(user=outsider_parent).exists())
        NotificationRecipient.objects.filter(user=self.student).update(read_at=timezone.now())
        readers = self.get(f'/announcements/{item["id"]}/readers').json()
        self.assertEqual([x['user']['username'] for x in readers['readers']], ['ap_s1'])
        self.assertEqual(readers['announcement']['readCount'], 1)
        make('ap_new_student', 'student')  # keyin kelganlar "yuborilgan paytdagi" sonni o'zgartirmaydi
        self.assertEqual(self.get('/announcements').json()['items'][0]['audienceSize'], 2)
        one = self.post('/announcements', {'audience': {'kind': 'user', 'userId': str(self.student.pk)}, 'text': 'Salom'}).json()
        self.assertEqual((one['audience']['user']['username'], one['audienceSize']), ('ap_s1', 1))
        self.assertEqual(self.get('/announcements').json()['activeUsers'], {'teachers': 1, 'students': 2})
        self.assertEqual(self.post('/announcements', {'audience': {'kind': 'all'}, 'text': ' '}).status_code, 400)
        self.assertEqual(self.post('/announcements', {'audience': {'kind': 'x'}, 'text': 'a'}).status_code, 400)

    def test_send_to_several_selected_users_and_to_all_teachers(self):
        t2 = make('ap_t2', 'teacher', first_name='Bobur')
        t3 = make('ap_t3', 'teacher', first_name='Dilnoza')
        with self.captureOnCommitCallbacks(execute=True):
            r = self.post('/announcements', {'audience': {'kind': 'users', 'userIds': [str(self.teacher.pk), str(t2.pk)]}, 'text': "Yig'ilish"})
        self.assertEqual(r.status_code, 201, r.content)
        item = r.json()
        self.assertEqual(item['audience']['kind'], 'users')
        self.assertEqual(sorted(u['username'] for u in item['audience']['users']), ['ap_t1', 'ap_t2'])
        self.assertEqual(item['audienceSize'], 2)
        self.assertFalse(NotificationRecipient.objects.filter(user=t3).exists())
        self.assertEqual(self.get('/announcements').json()['items'][0]['audience']['kind'], 'users')
        teachers = self.post('/announcements', {'audience': {'kind': 'teachers'}, 'text': "Hammaga o'qituvchilar"}).json()
        self.assertEqual((teachers['audience'], teachers['audienceSize']), ({'kind': 'teachers'}, 3))
        students = self.post('/announcements', {'audience': {'kind': 'students'}, 'text': "O'quvchilar"}).json()
        self.assertEqual((students['audience'], students['audienceSize']), ({'kind': 'students'}, 1))
        bad = [
            {'kind': 'users', 'userIds': []},
            {'kind': 'users'},
        ]
        for audience in bad:
            self.assertEqual(self.post('/announcements', {'audience': audience, 'text': 'a'}).status_code, 400, audience)
        missing = self.post('/announcements', {'audience': {'kind': 'users', 'userIds': [str(self.teacher.pk), str(self.admin.pk), 'x']},
                                               'text': 'a'})
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.json()['error']['details']['userIds'], [str(self.admin.pk), 'x'])  # qaysilari topilmadi
        twice = self.post('/announcements', {'audience': {'kind': 'users', 'userIds': [str(t2.pk), str(t2.pk)]}, 'text': 'b'}).json()
        self.assertEqual(twice['audienceSize'], 1)  # takrorlangan id bir marta
        self.assertEqual(self.get('/announcements/recipients?q=ap_&role=parent').json(), [])
        only_teachers = [u['username'] for u in self.get('/announcements/recipients?q=ap_&role=teacher').json()]
        self.assertEqual(sorted(only_teachers), ['ap_t1', 'ap_t2', 'ap_t3'])

    def test_recipient_search(self):
        self.assertEqual(self.get('/announcements/recipients?q=').json(), [])
        names = [u['username'] for u in self.get('/announcements/recipients?q=@JASUR').json()]
        self.assertEqual(names, ['ap_s1'])
        for i in range(8):
            make(f'ap_many{i}', 'student', first_name='Many')
        self.assertEqual(len(self.get('/announcements/recipients?q=many').json()), 8)  # 20 tagacha (bir nechtasini tanlash)
        self.assertEqual(self.get('/announcements/recipients?q=ap_admin').json(), [])  # adminlar chiqmaydi
