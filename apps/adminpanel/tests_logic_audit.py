"""Admin panel: davomat hamma joyda bitta qoidadan, parallel to'lov belgisi yo'qolmaydi, e'lonlar ro'yxati yengil (2026-12-22)."""
import threading
from datetime import timedelta

from django.db import connection
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.lessons.models import Attendance, Course, Enrollment, Lesson
from apps.notifications.models import Notification, NotificationRecipient

from . import content, services
from .models import PlanPayment, TeacherSubscription


class AttendanceTests(APITestCase):
    """Guruhda bitta o'quvchi (darsga kelmagan) va darsga kirib, keyin guruhdan chiqqan bitta odam: davomat 0%."""

    def setUp(self):
        now = timezone.now()
        self.teacher = User.objects.create_user('ad_t', password='x', role=User.Role.TEACHER, is_approved=True)
        # sinov davri darsdan oldin boshlangan: aks holda yarim tundan keyingi 50 daqiqada (dars "kecha") test yiqilardi
        User.objects.filter(pk=self.teacher.pk).update(date_joined=now - timedelta(days=5))
        self.teacher.refresh_from_db()
        services.ensure_subscription(self.teacher)
        stays, gone = (User.objects.create_user(name, password='x', role=User.Role.STUDENT) for name in ('ad_1', 'ad_2'))
        course = Course.objects.create(teacher=self.teacher, title='K')
        Enrollment.objects.create(
            course=course, student=stays, status=Enrollment.Status.APPROVED, joined_at=now - timedelta(days=30))
        lesson = Lesson.objects.create(
            course=course, starts_at=now - timedelta(minutes=50), duration_min=45, status=Lesson.Status.FINISHED)
        Attendance.objects.create(lesson=lesson, student=gone, joined_at=now)

    def test_every_screen_shows_the_same_rate(self):
        self.assertEqual(content.dashboard_summary()['topCourses'][0]['attendanceRate'], 0.0)
        self.assertEqual(content.dashboard_trends('year')['attendanceRate'][-1], 0.0)
        self.assertEqual(content.teacher_stats(self.teacher.pk)['attendanceRate'], 0.0)
        detail = services.teacher_detail(self.teacher.pk)
        self.assertEqual((detail['recentLessons'][0]['attended'], detail['recentLessons'][0]['enrolled']), (0, 1))
        self.assertEqual(detail['activity'], 'low')


class AnnouncementListTests(APITestCase):
    def test_the_list_does_not_run_a_query_per_announcement(self):
        admin = User.objects.create_user('ad_a', password='x', role=User.Role.ADMIN)
        people = [User.objects.create_user(f'ad_s{i}', password='x', role=User.Role.STUDENT) for i in range(3)]

        def announce():
            note = Notification.objects.create(
                sender=admin, description='x', kind=content.KIND, target_type=Notification.Target.USERS)
            for person in people:
                NotificationRecipient.objects.create(
                    notification=note, user=person, read_at=timezone.now() if person is people[0] else None)

        announce()
        with self.assertNumQueries(3):
            row = content.announcements()['items'][0]
        self.assertEqual((row['audienceSize'], row['readCount'], row['audience']), (3, 1, {'kind': 'all'}))
        announce(), announce()
        with self.assertNumQueries(3):
            self.assertEqual(len(content.announcements()['items']), 3)


class ParallelPaymentTests(TransactionTestCase):
    def setUp(self):
        for key, price in (('demo', 0), ('start', 10), ('pro', 20), ('business', 30)):
            services.Plan.objects.get_or_create(key=key, defaults={'name': key, 'price_monthly': price, 'trial_days': 7})

    @skipUnlessDBFeature('has_select_for_update')
    def test_two_extensions_at_once_are_both_counted(self):
        teacher = User.objects.create_user('ad_p', password='x', role=User.Role.TEACHER, is_approved=True)
        services.move_plan(teacher_id=teacher.pk, plan_id='pro', months=1)
        barrier, errors = threading.Barrier(5), []

        def work():
            try:
                barrier.wait()
                services.extend_subscription(teacher_id=teacher.pk, months=1)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=work) for _i in range(5)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])
        sub = TeacherSubscription.objects.get(teacher=teacher)
        self.assertEqual((sub.months_paid, PlanPayment.objects.filter(teacher=teacher).count()), (6, 6))
        self.assertEqual(sub.paid_until, services.add_months(services.today(), 6))


class LimitsTests(APITestCase):
    """Juda uzun ism yoki juda katta son bazaga yetib bormaydi (Postgresda 500 bo'lar edi)."""

    def setUp(self):
        admin = User.objects.create_user('ad_l', password='x', role=User.Role.SUPER_ADMIN)
        self.client.force_authenticate(admin)

    def test_long_names_are_refused(self):
        good = {'name': 'Ali Valiyev', 'subject': 'Fizika', 'phone': '901112233', 'trialDays': 7}
        for bad in ({'name': 'a' * 151}, {'name': 'Ali ' + 'b' * 151}, {'subject': 'f' * 101}):
            resp = self.client.post('/api/admin/v1/demo-teachers', {**good, **bad}, format='json')
            self.assertEqual(resp.status_code, 400, bad)

    def test_huge_plan_numbers_are_refused(self):
        for data in ({'pro': {'priceMonthly': 20, 'limits': {'maxStudents': 10 ** 12}}},
                     {'demo': {'priceMonthly': 0, 'trialDays': 10 ** 10}}):
            resp = self.client.put('/api/admin/v1/plans', data, format='json')
            if resp.status_code == 405:
                resp = self.client.patch('/api/admin/v1/plans', data, format='json')
            self.assertEqual(resp.status_code, 400, data)
