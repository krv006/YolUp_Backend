"""2026-12-06 auditi bo'yicha tuzatishlar: har topilma uchun qisqa tekshiruv."""
import asyncio
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import StreamingHttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts import services as account_services
from apps.accounts.models import ParentChildLink, User, UserSession
from apps.lessons.models import Course, Enrollment, Lesson, LessonRating

PASSWORD = 'StrongPass123!'
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 32


def make(username, role=User.Role.STUDENT, **extra):
    user = User(username=username, role=role, **extra)
    user.set_password(PASSWORD)
    user.save()
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


class Base(APITestCase):
    def setUp(self):
        cache.clear()
        self.teacher = make('a_teacher', User.Role.TEACHER)
        self.other_teacher = make('b_teacher', User.Role.TEACHER)
        self.s1 = make('a_s1')
        self.s2 = make('a_s2')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        self.foreign = Course.objects.create(teacher=self.other_teacher, title='Begona')
        for student in (self.s1, self.s2):
            Enrollment.objects.create(course=self.course, student=student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now() + timedelta(hours=1), duration_min=45)


class SmallFixesTests(Base):
    def test_certificate_accepts_only_pdf_and_images(self):  # 1
        api = client_for(self.teacher)
        url = '/api/v1/auth/me/certificates/'
        html = api.post(url, {'file': SimpleUploadedFile('x.html', b'<script>alert(1)</script>')}, format='multipart')
        self.assertEqual(html.status_code, 400)
        fake = api.post(url, {'file': SimpleUploadedFile('x.png', b'<svg></svg>')}, format='multipart')
        self.assertEqual(fake.status_code, 400)
        ok = api.post(url, {'file': SimpleUploadedFile('x.png', PNG)}, format='multipart')
        self.assertEqual(ok.status_code, 201, ok.content)

    def test_lesson_cannot_be_moved_to_a_foreign_course(self):  # 4
        api = client_for(self.teacher)
        resp = api.patch(f'/api/v1/lessons/{self.lesson.id}/', {'course': str(self.foreign.id)}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.course_id, self.course.id)

    def test_bad_uuid_parameter_is_400(self):  # 6
        resp = client_for(self.teacher).get('/api/v1/exams/?course=abc')
        self.assertEqual((resp.status_code, resp.json()['success']), (400, False))

    def test_ratings_are_private_to_the_teacher(self):  # 7
        LessonRating.objects.create(lesson=self.lesson, student=self.s1, stars=1, description="yomon")
        LessonRating.objects.create(lesson=self.lesson, student=self.s2, stars=5)
        url = f'/api/v1/lessons/{self.lesson.id}/ratings/'
        self.assertEqual(client_for(self.teacher).get(url).json()['count'], 2)
        rows = client_for(self.s2).get(url).json()['results']
        self.assertEqual([r['stars'] for r in rows], [5])

    def test_cancelled_lesson_cannot_be_finished(self):  # 20
        from rest_framework.exceptions import ValidationError

        from apps.lessons.services import finish_lesson

        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.CANCELLED)
        self.lesson.refresh_from_db()
        with self.assertRaises(ValidationError):
            finish_lesson(teacher=self.teacher, lesson=self.lesson, post_recording=False)

    def test_recording_chunk_is_refused_for_a_lesson_that_is_not_live(self):  # 8
        resp = client_for(self.teacher).post(
            f'/api/v1/lessons/{self.lesson.id}/recording/audio/', {'chunk': SimpleUploadedFile('a.webm', b'x' * 10)},
            format='multipart',
        )
        self.assertEqual(resp.status_code, 400)

    def test_board_rejects_bad_sheet_index_and_width(self):  # 14
        from rest_framework.exceptions import ValidationError

        from apps.board import services as board

        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.LIVE)
        stroke = {'points': [[1, 1], [2, 2]], 'width': 3}
        with self.assertRaises(ValidationError):
            board.add_stroke(user=self.teacher, lesson_id=self.lesson.id, sheet_index=-1, stroke=stroke)
        with self.assertRaises(ValidationError):
            board.add_stroke(user=self.teacher, lesson_id=self.lesson.id, sheet_index=0, stroke={**stroke, 'width': 'abc'})
        clean = board.add_stroke(user=self.teacher, lesson_id=self.lesson.id, sheet_index=0, stroke=stroke)
        self.assertEqual(clean['width'], 3)

    def test_search_counts_in_the_database(self):  # 11
        for i in range(7):
            Lesson.objects.create(course=self.course, title=f'Kasrlar {i}', starts_at=timezone.now() + timedelta(days=i + 1))
        body = client_for(self.teacher).get('/api/v1/search/?q=kasr&type=lessons&page_size=5').json()
        self.assertEqual((body['count'], len(body['results'])), (7, 5))
        self.assertIn('q=kasr', body['next'])


class InvitationTests(Base):  # 2
    def test_stranger_student_gets_an_invitation_and_no_direct_write(self):
        from apps.chat import contacts

        stranger = make('a_stranger')
        resp = client_for(self.teacher).post(f'/api/v1/courses/{self.course.id}/enroll/', {'student_id': str(stranger.id)})
        self.assertEqual((resp.json()['status'], resp.json()['invited']), ('pending', True))
        self.assertNotEqual(contacts.can_message(self.teacher, stranger), contacts.WRITE)
        resp = client_for(stranger).post('/api/v1/courses/invitations/respond/', {'enrollment_id': resp.json()['id'], 'action': 'accept'})
        self.assertEqual(resp.json()['status'], 'approved')
        self.assertEqual(contacts.can_message(self.teacher, stranger), contacts.WRITE)

    def test_own_student_from_another_group_is_added_directly(self):
        second = Course.objects.create(teacher=self.teacher, title='Geometriya')
        resp = client_for(self.teacher).post(f'/api/v1/courses/{second.id}/enroll/', {'student_id': str(self.s1.id)})
        self.assertEqual((resp.json()['status'], resp.json()['invited']), ('approved', False))

    def test_declined_invitation_cannot_be_resent(self):
        stranger = make('a_stranger')
        api = client_for(self.teacher)
        enrollment_id = api.post(f'/api/v1/courses/{self.course.id}/enroll/', {'student_id': str(stranger.id)}).json()['id']
        client_for(stranger).post('/api/v1/courses/invitations/respond/', {'enrollment_id': enrollment_id, 'action': 'decline'})
        self.assertEqual(api.post(f'/api/v1/courses/{self.course.id}/enroll/', {'student_id': str(stranger.id)}).status_code, 400)


@override_settings(SMS_BACKEND='console')
class AccountSecurityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = make('a_owner', User.Role.TEACHER, phone='+998901234567', phone_verified=True)

    def link_intruder(self):
        intruder = make('a_intruder', User.Role.PARENT, phone='+998907777777')
        account_services._link_accounts(self.owner, intruder)
        return intruder

    def test_unlink_endpoint(self):  # 3
        intruder = self.link_intruder()
        resp = client_for(self.owner).delete(f'/api/v1/auth/account-links/{intruder.id}/')
        self.assertEqual((resp.status_code, resp.json()['linked_accounts']), (200, []))
        intruder.refresh_from_db()
        self.assertIsNone(intruder.link_group)

    def test_password_reset_detaches_foreign_but_keeps_own_role_account(self):  # 3
        from apps.core import sms

        intruder = self.link_intruder()
        own_parent = make('a_owner_parent', User.Role.PARENT, phone='+998901234567')
        account_services._link_accounts(self.owner, own_parent)
        api = APIClient()
        api.post('/api/v1/auth/password/reset/request/', {'phone': '+998901234567'})
        code = sms.sent[-1][1].split(':')[1].strip()[:5]
        token = api.post('/api/v1/auth/password/reset/verify/', {'phone': '+998901234567', 'code': code}).json()['reset_token']
        self.assertEqual(api.post('/api/v1/auth/password/reset/confirm/', {'reset_token': token, 'password': 'Brand9New!pass'}).status_code, 200)
        for user in (self.owner, intruder, own_parent):
            user.refresh_from_db()
        self.assertEqual(self.owner.link_group, own_parent.link_group)
        self.assertNotEqual(intruder.link_group, self.owner.link_group)

    def test_unverified_phone_cannot_reset_the_password(self):  # 9
        make('a_unverified', phone='+998905550000')
        self.assertEqual(APIClient().post('/api/v1/auth/password/reset/request/', {'phone': '+998905550000'}).status_code, 404)

    def test_switch_to_a_2fa_account_asks_for_the_code(self):  # 3
        intruder = self.link_intruder()
        User.objects.filter(pk=self.owner.pk).update(two_factor_enabled=True)
        resp = client_for(intruder).post(f'/api/v1/auth/switch/{self.owner.id}/')
        self.assertTrue(resp.json()['two_factor_required'])
        self.assertNotIn('access', resp.json())

    def test_password_change_ends_other_sessions_and_their_push_devices(self):  # 17, 18
        from apps.notifications.models import PushDevice

        current = UserSession.objects.create(user=self.owner)
        other = UserSession.objects.create(user=self.owner)
        PushDevice.objects.create(user=self.owner, device_id='d1', token='t', platform='android', session=other)
        request = RequestFactory().post('/')
        request.auth = {'sid': str(current.id)}
        account_services.change_password(user=self.owner, current_password=PASSWORD, new_password='Brand9New!pass', request=request)
        current.refresh_from_db()
        other.refresh_from_db()
        self.assertIsNone(current.revoked_at)
        self.assertIsNotNone(other.revoked_at)
        self.assertFalse(PushDevice.objects.filter(device_id='d1').exists())

    def test_login_is_locked_per_account_whatever_the_ip(self):  # 10
        from apps.accounts.views import ACCOUNT_FAIL_LIMIT

        cache.set('login_fail_acct:a_owner', ACCOUNT_FAIL_LIMIT, 600)
        resp = APIClient().post('/api/v1/auth/login/', {'username': 'a_owner', 'password': PASSWORD}, REMOTE_ADDR='10.9.9.9')
        self.assertEqual(resp.status_code, 429)

    def test_declined_parent_request_has_a_cooldown(self):  # 19
        parent = make('a_parent', User.Role.PARENT)
        student = make('a_child')
        link = ParentChildLink.objects.create(parent=parent, student=student, status=ParentChildLink.Status.DECLINED,
                                              responded_at=timezone.now())
        resp = client_for(parent).post('/api/v1/auth/links/request/', {'username': student.username})
        self.assertEqual(resp.status_code, 429, resp.content)
        ParentChildLink.objects.filter(pk=link.pk).update(responded_at=timezone.now() - timedelta(days=2))
        self.assertIn(client_for(parent).post('/api/v1/auth/links/request/', {'username': student.username}).status_code, (200, 201))


@override_settings(SMS_BACKEND='eskiz', SMS_ALLOWED_PREFIXES='998', SMS_DAILY_BUDGET=1)
class SmsGuardTests(TestCase):  # 10
    def test_foreign_prefix_and_daily_budget(self):
        from apps.core import sms

        cache.clear()
        with mock.patch.object(sms, '_eskiz_send') as send:
            with self.assertRaises(sms.SmsBlocked):
                sms.send_sms('+79001234567', 'x')
            sms.send_sms('+998901234567', 'x')
            with self.assertRaises(sms.SmsFailed):
                sms.send_sms('+998901234568', 'x')
        self.assertEqual(send.call_count, 1)


class StreamingTests(TestCase):  # 5
    def test_sync_iterators_are_sent_chunk_by_chunk_under_asgi(self):
        def body():
            yield b'first'
            raise RuntimeError('ikkinchi bo\'lak')

        async def first_part():
            async for part in StreamingHttpResponse(body()):
                return part

        self.assertEqual(asyncio.run(first_part()), b'first')  # avval hammasi ro'yxatga yig'ilardi — xato birinchi bo'lakdan oldin


class AdminPlanTests(APITestCase):  # 22
    def test_missing_limits_are_kept(self):
        from apps.adminpanel import services as admin_services
        from apps.adminpanel.models import Plan

        admin_services.plans_by_key()
        Plan.objects.filter(key='start').update(max_students=80)
        admin = make('a_admin', User.Role.ADMIN)
        resp = client_for(admin).put('/api/admin/v1/plans', {'start': {'priceMonthly': 25, 'trialDays': None}}, format='json')
        self.assertEqual(resp.status_code, 204, resp.content)
        self.assertEqual(Plan.objects.get(key='start').max_students, 80)
        resp = client_for(admin).put('/api/admin/v1/plans', {'start': {'priceMonthly': 25, 'trialDays': None, 'limits': []}}, format='json')
        self.assertEqual(resp.status_code, 400)
