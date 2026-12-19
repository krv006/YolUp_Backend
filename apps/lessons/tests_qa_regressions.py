"""APK sinovida (2026-12-18) topilgan backend nuqsonlari: yopiq guruh, dars raqami, o'tkazib yuborilgan dars, bog'lanish oqimi."""
from datetime import timedelta

from django.utils import timezone
from django.test import TransactionTestCase
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.lessons.models import Course, Enrollment, Lesson
from apps.notifications.models import NotificationRecipient


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


def api(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def results(response):
    body = response.json()
    return body['results'] if isinstance(body, dict) and 'results' in body else body


class ClosedGroupTests(APITestCase):
    """D6: yopiq (`is_listed=false`) guruh katalogda ko'rinmaydi va katalogdan so'rov qabul qilmaydi."""

    def setUp(self):
        self.teacher = make('cg_t', User.Role.TEACHER)
        self.student = make('cg_s', User.Role.STUDENT)
        self.open = Course.objects.create(teacher=self.teacher, title='Ochiq')
        self.closed = Course.objects.create(teacher=self.teacher, title='Yopiq', is_listed=False)

    def catalog(self, user, teacher=None):
        params = {'teacher': teacher} if teacher else {}
        return [row['title'] for row in results(api(user).get('/api/v1/courses/catalog/', params))]

    def test_catalog_hides_closed_groups(self):
        for ref in (str(self.teacher.id), 'cg_t', '@CG_T'):
            self.assertEqual(self.catalog(self.student, ref), ['Ochiq'], ref)

    def test_student_sees_no_groups_until_a_teacher_is_chosen(self):
        other = make('cg_t2', User.Role.TEACHER)
        Course.objects.create(teacher=other, title='Boshqa')
        self.assertEqual(self.catalog(self.student), [])
        self.assertEqual(self.catalog(self.student, 'cg_t2'), ['Boshqa'])
        self.assertEqual(self.catalog(self.student, 'cg_'), [])  # faqat aniq username
        self.assertEqual(self.catalog(make('cg_p', User.Role.PARENT)), ['Boshqa', 'Ochiq'])  # ota-onada o'zgarmagan
        User.objects.filter(pk=other.pk).update(is_approved=False)
        self.assertEqual(self.catalog(self.student, 'cg_t2'), [])

    def test_request_to_a_closed_group_is_refused(self):
        r = api(self.student).post(f'/api/v1/courses/{self.closed.id}/enroll/', {}, format='json')
        self.assertEqual(r.status_code, 403, r.content)
        self.assertFalse(Enrollment.objects.filter(course=self.closed).exists())

    def test_a_teacher_invite_into_a_closed_group_can_be_accepted(self):
        Enrollment.objects.create(course=self.closed, student=self.student, status='pending', invited_by=self.teacher)
        r = api(self.student).post(f'/api/v1/courses/{self.closed.id}/enroll/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Enrollment.objects.get(course=self.closed).status, 'approved')

    def test_teacher_can_toggle_listing(self):
        r = api(self.teacher).patch(f'/api/v1/courses/{self.open.id}/', {'is_listed': False}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(r.json()['is_listed'])

    def test_join_request_answers_with_a_pending_status(self):
        """D7: "Qo'shilish" bosilganda backend javob qaytaradi (201 + pending); javobsizlik mijoz tomonida edi."""
        r = api(self.student).post(f'/api/v1/courses/{self.open.id}/enroll/', {}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['status'], 'pending')


class LessonLabelTests(APITestCase):
    """B1/B3/D15: mavzusiz darslar tartib raqami bilan, o'tkazib yuborilgan va band qilmaydigan darslar belgilanadi."""

    def setUp(self):
        self.teacher = make('ll_t', User.Role.TEACHER)
        self.student = make('ll_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Ingliz tili')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        now = timezone.now()
        self.missed = Lesson.objects.create(course=self.course, starts_at=now - timedelta(days=2), duration_min=60)
        self.done = Lesson.objects.create(course=self.course, starts_at=now - timedelta(days=1), duration_min=60, status=Lesson.Status.FINISHED)
        self.cancelled = Lesson.objects.create(course=self.course, starts_at=now - timedelta(hours=12), duration_min=60, status=Lesson.Status.CANCELLED)
        self.next = Lesson.objects.create(course=self.course, starts_at=now + timedelta(days=1), duration_min=60)

    def rows(self):
        return {row['id']: row for row in results(api(self.teacher).get(f'/api/v1/lessons/?course={self.course.id}'))}

    def test_number_skips_cancelled_lessons(self):
        rows = self.rows()
        self.assertEqual(rows[str(self.missed.id)]['number'], 1)
        self.assertEqual(rows[str(self.done.id)]['number'], 2)
        self.assertEqual(rows[str(self.next.id)]['number'], 3)  # bekor qilingan dars sanalmaydi

    def test_missed_and_blocks_slot_flags(self):
        rows = self.rows()
        self.assertTrue(rows[str(self.missed.id)]['is_missed'])
        self.assertFalse(rows[str(self.next.id)]['is_missed'])
        self.assertFalse(rows[str(self.done.id)]['is_missed'])
        self.assertTrue(rows[str(self.next.id)]['blocks_slot'])
        self.assertFalse(rows[str(self.done.id)]['blocks_slot'])
        self.assertFalse(rows[str(self.cancelled.id)]['blocks_slot'])

    def test_schedule_and_reminder_use_the_number(self):
        from apps.lessons.services import lesson_label

        self.assertEqual(lesson_label(self.next), 'Ingliz tili · 3-dars')
        start = (timezone.now() - timedelta(days=3)).isoformat()
        end = (timezone.now() + timedelta(days=3)).isoformat()
        body = api(self.student).get('/api/v1/schedule/', {'from': start, 'to': end}).json()
        items = body if isinstance(body, list) else body.get('results', body.get('items', []))
        numbers = sorted(item['number'] for item in items if item.get('type') == 'lesson' and item['number'])
        self.assertEqual(numbers, [1, 2, 3])  # bekor qilingan darsda raqam yo'q, qolganlari 1..3


class ParentLinkFlowTests(APITestCase):
    """D10/D11: bog'lanish so'rovini o'quvchi API orqali ko'radi va tasdiqlaydi; ota-ona kutilayotganini ro'yxatda ko'radi."""

    def setUp(self):
        self.parent = make('pl_p', User.Role.PARENT)
        self.student = make('pl_s', User.Role.STUDENT)

    def test_student_sees_and_approves_the_pending_request(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = api(self.parent).post('/api/v1/auth/links/request/', {'username': 'pl_s'}, format='json')
        self.assertIn(r.status_code, (200, 201), r.content)
        notice = NotificationRecipient.objects.get(user=self.student, notification__kind='link.request').notification
        self.assertEqual(notice.link_type, 'link')
        listed = results(api(self.student).get('/api/v1/auth/links/'))
        link = next(row for row in listed if row['id'] == notice.link_id)  # bildirishnoma link_id si ro'yxatdagi id bilan bir xil
        self.assertEqual(link['status'], 'pending')
        done = api(self.student).post(f"/api/v1/auth/links/{notice.link_id}/respond/", {'action': 'approve'}, format='json')
        self.assertEqual(done.status_code, 200, done.content)
        self.assertEqual(ParentChildLink.objects.get(pk=notice.link_id).status, 'approved')

    def test_parent_sees_the_pending_link_while_results_are_empty(self):
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status='pending')
        listed = results(api(self.parent).get('/api/v1/auth/links/'))
        self.assertEqual([row['status'] for row in listed], ['pending'])
        summary = api(self.parent).get('/api/v1/analytics/children/summary/').json()
        self.assertEqual(summary, [])  # tablar bo'sh; sababini `auth/links/` dagi `pending` ko'rsatadi


class CourseMultipartTests(APITestCase):
    def test_multipart_course_create_keeps_the_group_listed(self):
        teacher = make('mp_t', User.Role.TEACHER)
        r = api(teacher).post('/api/v1/courses/', {'title': 'Multipart guruh', 'subject': 'math'}, format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()['is_listed'])


class EnrollRunsInTransactionTests(TransactionTestCase):
    """`select_for_update()` tranzaksiyasiz chaqirilsa Postgresda xato beradi (sqlite buni bilmaydi): `enroll` atomic bo'lishi shart."""

    def test_row_lock_is_taken_inside_a_transaction(self):
        from unittest import mock

        from django.db import connection

        teacher, student = make('tx_t', User.Role.TEACHER), make('tx_s', User.Role.STUDENT)
        course = Course.objects.create(teacher=teacher, title='Tx')
        seen = []
        real = Enrollment.objects.select_for_update

        def spy(*args, **kwargs):
            seen.append(connection.in_atomic_block)
            return real(*args, **kwargs)

        with mock.patch.object(type(Enrollment.objects), 'select_for_update', side_effect=spy):
            r = api(student).post(f'/api/v1/courses/{course.id}/enroll/', {}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(seen and all(seen), seen)
