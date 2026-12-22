import io

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from apps.lessons.models import Course, Lesson, LessonRecording

from .models import ParentChildLink, User

PASSWORD = 'StrongPass123!'


def register(client, username, role, **extra):
    """Testlar uchun umumiy yordamchi — o'qituvchi darhol tasdiqlanadi,
    aks holda deyarli barcha testlar (register -> course.create va h.k.) buziladi.
    Tasdiqlash oqimining o'zi alohida testda tekshiriladi (TeacherActivationTests)."""
    resp = client.post('/api/v1/auth/register/', {
        'username': username, 'password': PASSWORD, 'role': role, **extra,
    })
    if resp.status_code == 201 and role == 'teacher':
        User.objects.filter(username=username).update(is_approved=True)
    return resp


def link_users(*usernames):
    """Testlar uchun: akkauntlarni to'g'ridan-to'g'ri bog'laydi (parol bilan bog'lash alohida testlanadi)."""
    from . import services

    users = [User.objects.get(username=name) for name in usernames]
    for other in users[1:]:
        services._link_accounts(users[0], other)


def login(client, username):
    # `LoginView` o'z `ScopedRateThrottle` iga ega — u testlarda ham ishlaydi va hisoblagich (LocMem, bitta IP) testlar
    # orasida saqlanadi: tez yurgan to'plam 300/min dan oshib, begona testlarda 429 berar edi
    cache.delete(ScopedRateThrottle.cache_format % {'scope': 'login', 'ident': '127.0.0.1'})
    resp = client.post('/api/v1/auth/login/', {'username': username, 'password': PASSWORD})
    return resp.json()['access']


class AuthTests(APITestCase):
    def test_register_and_login_teacher(self):
        resp = register(self.client, 'teacher1', 'teacher')
        self.assertEqual(resp.status_code, 201)
        token = login(self.client, 'teacher1')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        me = self.client.get('/api/v1/auth/me/')
        self.assertEqual(me.json()['role'], 'teacher')

    def test_student_can_register_publicly(self):
        resp = register(self.client, 'student1', 'student')
        self.assertEqual(resp.status_code, 201)
        token = login(self.client, 'student1')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        me = self.client.get('/api/v1/auth/me/')
        self.assertEqual(me.json()['role'], 'student')
        # ota-ona keyin bog'lanishi uchun invite_code hali ham beriladi
        self.assertTrue(me.json()['invite_code'])

    def test_register_returns_tokens_for_immediate_auto_login(self):
        """Ro'yxatdan o'tish javobida access/refresh bo'lishi kerak — alohida
        `/login/` chaqirmasdan darhol autentifikatsiyalash mumkin bo'lishi uchun."""
        resp = register(self.client, 'autologin1', 'teacher')
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertIn('access', body)
        self.assertIn('refresh', body)

        me = self.client.get('/api/v1/auth/me/', HTTP_AUTHORIZATION=f"Bearer {body['access']}")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()['username'], 'autologin1')

    def test_unknown_role_cannot_register_publicly(self):
        resp = register(self.client, 'weird1', 'admin')
        self.assertEqual(resp.status_code, 400)
        body = resp.json()
        self.assertFalse(body['success'])
        self.assertIn('error', body)

    def test_error_envelope_shape(self):
        resp = self.client.post('/api/v1/auth/login/', {'username': 'nobody', 'password': 'x'})
        self.assertEqual(resp.status_code, 401)
        body = resp.json()
        self.assertFalse(body['success'])
        self.assertIn('code', body['error'])
        self.assertIn('message', body['error'])

    def test_update_avatar(self):
        register(self.client, 'teacher2', 'teacher')
        token = login(self.client, 'teacher2')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

        buf = io.BytesIO()
        Image.new('RGB', (10, 10), 'red').save(buf, format='PNG')
        avatar = SimpleUploadedFile('avatar.png', buf.getvalue(), content_type='image/png')
        resp = self.client.patch(
            '/api/v1/auth/me/', {'avatar': avatar}, format='multipart',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['avatar'])
        self.assertIn('/media/avatars/', resp.json()['avatar'])

    def test_preferred_language_defaults_to_uz_and_is_updatable(self):
        register(self.client, 'lang1', 'student')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "lang1")}')

        self.assertEqual(self.client.get('/api/v1/auth/me/').json()['preferred_language'], 'uz')

        resp = self.client.patch('/api/v1/auth/me/', {'preferred_language': 'ru'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['preferred_language'], 'ru')
        # Boshqa "qurilma"dan (yangi so'rov) ham saqlangan qiymat qaytishi kerak.
        self.assertEqual(self.client.get('/api/v1/auth/me/').json()['preferred_language'], 'ru')

    def test_preferred_language_rejects_unsupported_code(self):
        register(self.client, 'lang2', 'student')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "lang2")}')

        resp = self.client.patch('/api/v1/auth/me/', {'preferred_language': 'fr'})
        self.assertEqual(resp.status_code, 400)

    def test_role_and_invite_code_stay_read_only_when_updating_language(self):
        register(self.client, 'lang3', 'student')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "lang3")}')
        original_invite_code = self.client.get('/api/v1/auth/me/').json()['invite_code']

        resp = self.client.patch('/api/v1/auth/me/', {
            'preferred_language': 'en', 'role': 'admin', 'invite_code': 'HACKED',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['role'], 'student')
        self.assertEqual(resp.json()['invite_code'], original_invite_code)

    def test_teacher_defaults_to_10_minute_lesson_reminder(self):
        """O'qituvchi darsni BOSHLASHI kerak, shuning uchun o'quvchi/ota-onaga
        (15 daqiqa) qaraganda ozroq (10 daqiqa) oldindan ogohlantiriladi."""
        register(self.client, 'reminder_teacher', 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "reminder_teacher")}')
        self.assertEqual(self.client.get('/api/v1/auth/me/').json()['lesson_reminder_minutes'], 10)

    def test_student_and_parent_default_to_15_minute_lesson_reminder(self):
        register(self.client, 'reminder_student', 'student')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "reminder_student")}')
        self.assertEqual(self.client.get('/api/v1/auth/me/').json()['lesson_reminder_minutes'], 15)

        register(self.client, 'reminder_parent', 'parent')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "reminder_parent")}')
        self.assertEqual(self.client.get('/api/v1/auth/me/').json()['lesson_reminder_minutes'], 15)

    def test_teacher_can_still_customize_own_reminder_minutes(self):
        register(self.client, 'reminder_custom', 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "reminder_custom")}')
        resp = self.client.patch('/api/v1/auth/me/', {'lesson_reminder_minutes': 20})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['lesson_reminder_minutes'], 20)


class CertificateTests(APITestCase):
    def upload(self, filename='cert.png'):
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), 'blue').save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_teacher_uploads_certificate_and_sees_it_on_profile(self):
        register(self.client, 'teacher3', 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "teacher3")}')

        resp = self.client.post('/api/v1/auth/me/certificates/', {
            'file': self.upload(), 'title': "IELTS 8.0",
        }, format='multipart')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['title'], 'IELTS 8.0')

        me = self.client.get('/api/v1/auth/me/')
        self.assertEqual(len(me.json()['certificates']), 1)
        self.assertEqual(me.json()['certificates'][0]['title'], 'IELTS 8.0')

    def test_non_teacher_cannot_upload_certificate(self):
        register(self.client, 'parent5', 'parent')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "parent5")}')
        resp = self.client.post('/api/v1/auth/me/certificates/', {'file': self.upload()}, format='multipart')
        self.assertEqual(resp.status_code, 403)

    def test_teacher_deletes_own_certificate(self):
        register(self.client, 'teacher4', 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "teacher4")}')
        cert_id = self.client.post(
            '/api/v1/auth/me/certificates/', {'file': self.upload()}, format='multipart',
        ).json()['id']

        resp = self.client.delete(f'/api/v1/auth/me/certificates/{cert_id}/')
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(len(self.client.get('/api/v1/auth/me/').json()['certificates']), 0)

    def test_teacher_cannot_delete_foreign_certificate(self):
        register(self.client, 'teacher5', 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "teacher5")}')
        cert_id = self.client.post(
            '/api/v1/auth/me/certificates/', {'file': self.upload()}, format='multipart',
        ).json()['id']

        register(self.client, 'teacher6', 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "teacher6")}')
        resp = self.client.delete(f'/api/v1/auth/me/certificates/{cert_id}/')
        self.assertEqual(resp.status_code, 404)


class TeacherActivationTests(APITestCase):
    """Yangi o'qituvchi darhol ishlay oladi (loyiha egasi qarori, 2026-10-05):
    `is_approved` standart True. Bayroq saqlanib qolgan — admin uni qo'lda
    False qilsa, o'qituvchi yana bloklanadi."""

    def test_new_teacher_can_work_immediately(self):
        resp = self.client.post('/api/v1/auth/register/', {
            'username': 'newteacher', 'password': PASSWORD, 'role': 'teacher',
        })
        self.assertTrue(resp.json()['is_approved'])

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "newteacher")}')
        self.assertEqual(
            self.client.post('/api/v1/courses/', {'title': 'Algebra'}).status_code, 201,
        )

    def test_admin_can_still_block_a_teacher_by_clearing_the_flag(self):
        register(self.client, 'blockedteacher', 'teacher')
        User.objects.filter(username='blockedteacher').update(is_approved=False)
        token = login(self.client, 'blockedteacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(self.client.post('/api/v1/courses/', {'title': 'Hack'}).status_code, 403)

        User.objects.create_user(username='admin1', password=PASSWORD, role=User.Role.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "admin1")}')
        teacher_id = User.objects.get(username='blockedteacher').id
        self.assertTrue(self.client.post(f'/api/v1/auth/teachers/{teacher_id}/approve/').json()['is_approved'])

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(self.client.post('/api/v1/courses/', {'title': 'Algebra'}).status_code, 201)

    def test_admin_is_notified_when_teacher_registers(self):
        from apps.notifications.models import NotificationRecipient

        admin = User.objects.create_user(username='admin_notif', password=PASSWORD, role=User.Role.ADMIN)
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post('/api/v1/auth/register/', {
                'username': 'notifteacher', 'password': PASSWORD, 'role': 'teacher',
            })
        self.assertEqual(resp.status_code, 201)
        recipients = NotificationRecipient.objects.filter(user=admin).select_related('notification')
        self.assertEqual(len(recipients), 1)
        self.assertIn('notifteacher', recipients[0].notification.description)
        self.assertEqual(recipients[0].notification.kind, 'teacher_pending_approval')

    def test_all_admins_notified_but_not_other_teachers(self):
        from apps.notifications.models import NotificationRecipient

        admin1 = User.objects.create_user(username='admin_a', password=PASSWORD, role=User.Role.ADMIN)
        admin2 = User.objects.create_user(username='admin_b', password=PASSWORD, role=User.Role.SUPER_ADMIN)
        register(self.client, 'bystander_teacher', 'teacher')
        bystander = User.objects.get(username='bystander_teacher')

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post('/api/v1/auth/register/', {
                'username': 'scopeteacher', 'password': PASSWORD, 'role': 'teacher',
            })

        self.assertTrue(NotificationRecipient.objects.filter(user=admin1).exists())
        self.assertTrue(NotificationRecipient.objects.filter(user=admin2).exists())
        self.assertFalse(NotificationRecipient.objects.filter(user=bystander).exists())

    def test_student_and_parent_registration_do_not_notify_admins(self):
        from apps.notifications.models import NotificationRecipient

        admin = User.objects.create_user(username='admin_noteach', password=PASSWORD, role=User.Role.ADMIN)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post('/api/v1/auth/register/', {
                'username': 'juststudent', 'password': PASSWORD, 'role': 'student',
            })
            self.client.post('/api/v1/auth/register/', {
                'username': 'justparent', 'password': PASSWORD, 'role': 'parent',
            })
        self.assertFalse(NotificationRecipient.objects.filter(user=admin).exists())

    def test_teacher_is_notified_when_approved(self):
        from apps.notifications.models import NotificationRecipient

        self.client.post('/api/v1/auth/register/', {
            'username': 'approveteacher', 'password': PASSWORD, 'role': 'teacher',
        })
        teacher = User.objects.get(username='approveteacher')
        User.objects.filter(pk=teacher.pk).update(is_approved=False)  # ro'yxatdan o'tganda True; admin tasdiqni bekor qilgan
        User.objects.create_user(username='admin_approve', password=PASSWORD, role=User.Role.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "admin_approve")}')

        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(f'/api/v1/auth/teachers/{teacher.id}/approve/')
        self.assertEqual(resp.status_code, 200)

        recipients = NotificationRecipient.objects.filter(user=teacher).select_related('notification')
        self.assertEqual(len(recipients), 1)
        self.assertEqual(recipients[0].notification.kind, 'teacher_approved')


class LinkFlowTests(APITestCase):
    def setUp(self):
        register(self.client, 'parent1', 'parent')
        self.parent_token = login(self.client, 'parent1')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.parent_token}')
        resp = self.client.post('/api/v1/auth/children/', {
            'username': 'child1', 'password': PASSWORD, 'first_name': 'Sardor',
        })
        self.invite_code = resp.json()['invite_code']
        self.child_token = login(self.client, 'child1')

    def test_child_create_gives_approved_link(self):
        link = ParentChildLink.objects.get(parent__username='parent1', student__username='child1')
        self.assertEqual(link.status, ParentChildLink.Status.APPROVED)
        self.assertTrue(self.invite_code.startswith('FK-'))

    def test_invite_code_flow_approve_and_revoke(self):
        register(self.client, 'parent2', 'parent')
        parent2_token = login(self.client, 'parent2')

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {parent2_token}')
        resp = self.client.post('/api/v1/auth/links/request/', {'invite_code': self.invite_code})
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['status'], 'pending')
        link_id = resp.json()['id']

        # student approves
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.child_token}')
        resp = self.client.post(f'/api/v1/auth/links/{link_id}/respond/', {'action': 'approve'})
        self.assertEqual(resp.json()['status'], 'approved')

        # student revokes any time (consent model)
        resp = self.client.post(f'/api/v1/auth/links/{link_id}/respond/', {'action': 'decline'})
        self.assertEqual(resp.json()['status'], 'declined')

    def test_wrong_invite_code_404(self):
        register(self.client, 'parent3', 'parent')
        token = login(self.client, 'parent3')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        resp = self.client.post('/api/v1/auth/links/request/', {'invite_code': 'FK-XXXX'})
        self.assertEqual(resp.status_code, 404)

    def _second_parent(self, name='parent9'):
        register(self.client, name, 'parent')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, name)}')

    def test_link_request_by_username(self):
        self._second_parent()
        resp = self.client.post('/api/v1/auth/links/request/', {'username': 'child1'})
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()['status'], 'pending')
        self.assertEqual(resp.json()['student']['username'], 'child1')

    def test_link_request_username_tolerates_keyboard_capitalisation(self):
        self._second_parent()
        resp = self.client.post('/api/v1/auth/links/request/', {'username': 'Child1'})
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()['student']['username'], 'child1')

    def test_ambiguous_case_variants_are_rejected_unless_exact(self):
        """`child1` bilan birga `CHILD1` ham bo'lsa, `Child1` qaysi biriga tegishli — noaniq."""
        old = User.objects.create_user(username='tmp', password=PASSWORD, role=User.Role.STUDENT)
        User.objects.filter(pk=old.pk).update(username='CHILD1')  # login kichik harfga o'tishidan oldingi hisob
        self._second_parent()
        self.assertEqual(
            self.client.post('/api/v1/auth/links/request/', {'username': 'Child1'}).status_code, 404,
        )
        resp = self.client.post('/api/v1/auth/links/request/', {'username': 'CHILD1'})
        self.assertEqual(resp.json()['student']['username'], 'CHILD1')

    def test_unknown_username_404_and_non_students_not_linkable(self):
        self._second_parent()
        self.assertEqual(
            self.client.post('/api/v1/auth/links/request/', {'username': 'nobody'}).status_code, 404,
        )
        register(self.client, 'some_teacher', 'teacher')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.parent_token}')
        self.assertEqual(
            self.client.post('/api/v1/auth/links/request/', {'username': 'some_teacher'}).status_code, 404,
        )

    def test_link_request_needs_username_or_invite_code(self):
        self._second_parent()
        resp = self.client.post('/api/v1/auth/links/request/', {})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('username', resp.json()['error']['details'])

    def test_username_wins_when_both_given(self):
        self._second_parent()
        resp = self.client.post('/api/v1/auth/links/request/', {
            'username': 'child1', 'invite_code': 'FK-XXXX',
        })
        self.assertEqual(resp.status_code, 201, resp.content)

    def test_taken_username_on_profile_update_reports_under_username_key(self):
        register(self.client, 'taken_name', 'student')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.child_token}')
        resp = self.client.patch('/api/v1/auth/me/', {'username': 'taken_name'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()['error']['details']['username'], ['Bu login band.'])
        # o'zining loginini qayta yuborish xato emas
        resp = self.client.patch('/api/v1/auth/me/', {'username': 'child1'}, format='json')
        self.assertEqual(resp.status_code, 200)

    def test_taken_username_message_is_translated(self):
        register(self.client, 'taken_name2', 'student')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.child_token}', HTTP_ACCEPT_LANGUAGE='ru')
        resp = self.client.patch('/api/v1/auth/me/', {'username': 'taken_name2'}, format='json')
        self.assertEqual(resp.json()['error']['details']['username'], ['Этот логин уже занят.'])

    def test_consent_requires_approved_link(self):
        register(self.client, 'parent4', 'parent')
        token = login(self.client, 'parent4')
        child_id = User.objects.get(username='child1').id
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        resp = self.client.post('/api/v1/auth/consents/', {
            'student': child_id, 'kind': 'analytics', 'granted': True,
        })
        self.assertEqual(resp.status_code, 403)

        # linked parent CAN set consent
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.parent_token}')
        resp = self.client.post('/api/v1/auth/consents/', {
            'student': child_id, 'kind': 'analytics', 'granted': True,
        })
        self.assertEqual(resp.status_code, 201)

    def test_student_cannot_create_child(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.child_token}')
        resp = self.client.post('/api/v1/auth/children/', {
            'username': 'child2', 'password': PASSWORD,
        })
        self.assertEqual(resp.status_code, 403)

    def test_teacher_can_create_child_without_parent_link(self):
        register(self.client, 'teacher_x', 'teacher')
        teacher_token = login(self.client, 'teacher_x')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {teacher_token}')

        resp = self.client.post('/api/v1/auth/children/', {
            'username': 'child_by_teacher', 'password': PASSWORD, 'first_name': 'Nodira',
        })
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(resp.json()['invite_code'].startswith('FK-'))

        # o'qituvchi ota-ona emas — bog'lanish yaratilmagan
        self.assertFalse(
            ParentChildLink.objects.filter(student__username='child_by_teacher').exists()
        )

        # yaratilgan o'quvchi o'zi login qila oladi
        student_token = login(self.client, 'child_by_teacher')
        self.assertTrue(student_token)


class LoginJournalTests(APITestCase):
    """Login jurnali: IP/qurilma o'zgarishi bayroqlari va tarix endpointi."""

    def setUp(self):
        register(self.client, 'lj_p', 'parent')
        self.parent_token = login(self.client, 'lj_p')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.parent_token}')
        self.child_id = self.client.post(
            '/api/v1/auth/children/', {'username': 'lj_s', 'password': PASSWORD},
        ).json()['id']
        self.client.credentials()

    def _login(self, username, ua, force=False):
        data = {'username': username, 'password': PASSWORD}
        if force:
            data['force'] = 'true'
        return self.client.post('/api/v1/auth/login/', data, HTTP_USER_AGENT=ua)

    def test_new_device_flagged(self):
        self._login('lj_s', 'Chrome/Telefon')
        # bitta akkaunt = bitta qurilma — qayta login qilish uchun force kerak
        self._login('lj_s', 'Chrome/Telefon', force=True)
        self._login('lj_s', 'Firefox/Kompyuter', force=True)  # qurilma o'zgardi

        token = self._login('lj_s', 'Firefox/Kompyuter', force=True).json()['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        rows = self.client.get('/api/v1/auth/logins/').json()
        self.assertGreaterEqual(len(rows), 4)
        # rows[1] — Firefox'ga o'tgan login (eng oxirgisi rows[0])
        self.assertTrue(rows[1]['new_device'])
        self.assertFalse(rows[2]['new_device'])  # Chrome -> Chrome

    def test_parent_sees_child_logins_stranger_not(self):
        self._login('lj_s', 'Chrome/Telefon')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.parent_token}')
        rows = self.client.get(f'/api/v1/auth/logins/?student={self.child_id}').json()
        self.assertGreaterEqual(len(rows), 1)
        self.assertIn('user_agent', rows[0])

        register(self.client, 'lj_p2', 'parent')
        p2 = login(self.client, 'lj_p2')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {p2}')
        r = self.client.get(f'/api/v1/auth/logins/?student={self.child_id}')
        self.assertEqual(r.status_code, 403)


class MultiDeviceLoginTests(APITestCase):
    """Login cheklovsiz — bitta akkaunt bir vaqtda istalgancha qurilmadan kiradi."""

    def setUp(self):
        register(self.client, 'md_t', 'teacher')

    def _login(self, ua):
        return self.client.post(
            '/api/v1/auth/login/',
            {'username': 'md_t', 'password': PASSWORD},
            HTTP_USER_AGENT=ua,
        )

    def test_multiple_devices_login_freely(self):
        responses = [
            self._login('Chrome/Windows'),
            self._login('Firefox/Mac'),
            self._login('Safari/iPhone'),
        ]
        for resp in responses:
            self.assertEqual(resp.status_code, 200)

        # hamma qurilmalarning tokenlari bir vaqtda ishlaydi
        for resp in responses:
            me = self.client.get(
                '/api/v1/auth/me/',
                HTTP_AUTHORIZATION=f"Bearer {resp.json()['access']}",
            )
            self.assertEqual(me.status_code, 200)

    def test_logout_blacklists_given_refresh_token(self):
        first = self._login('Chrome/Windows')
        access, refresh = first.json()['access'], first.json()['refresh']

        out = self.client.post(
            '/api/v1/auth/logout/', {'refresh': refresh}, HTTP_AUTHORIZATION=f'Bearer {access}',
        )
        self.assertEqual(out.status_code, 204)

        resp = self.client.post('/api/v1/auth/token/refresh/', {'refresh': refresh})
        self.assertEqual(resp.status_code, 401)

    def test_logout_does_not_affect_other_devices(self):
        first = self._login('Chrome/Windows')
        second = self._login('Firefox/Mac')

        self.client.post(
            '/api/v1/auth/logout/',
            {'refresh': second.json()['refresh']},
            HTTP_AUTHORIZATION=f"Bearer {second.json()['access']}",
        )

        # birinchi qurilma ishlashda davom etadi
        me = self.client.get(
            '/api/v1/auth/me/', HTTP_AUTHORIZATION=f"Bearer {first.json()['access']}",
        )
        self.assertEqual(me.status_code, 200)
        resp = self.client.post('/api/v1/auth/token/refresh/', {'refresh': first.json()['refresh']})
        self.assertEqual(resp.status_code, 200)

    def test_logout_requires_auth(self):
        resp = self.client.post('/api/v1/auth/logout/', {})
        self.assertEqual(resp.status_code, 401)

    def test_refresh_token_of_a_deleted_user_is_a_401_not_a_500(self):
        first = self._login('Chrome/Windows')
        User.objects.all().delete()  # hisob o'chirilgan, token hali amal qilmoqda
        resp = self.client.post('/api/v1/auth/token/refresh/', {'refresh': first.json()['refresh']})
        self.assertEqual(resp.status_code, 401)


class LinkedAccountsTests(APITestCase):
    """Bitta real inson bir xil telefon raqami bilan bir nechta rol-akkaunt
    (o'qituvchi/ota-ona/o'quvchi) ocha oladi — `phone` endi UNIQUE emas."""

    PHONE = '+998901234567'

    def test_same_phone_can_register_multiple_roles(self):
        r1 = register(self.client, 'multi_teacher', 'teacher', phone=self.PHONE)
        self.assertEqual(r1.status_code, 201)
        r2 = register(self.client, 'multi_parent', 'parent', phone=self.PHONE)
        self.assertEqual(r2.status_code, 201)

    def test_me_lists_linked_accounts(self):
        register(self.client, 'lt_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'lt_parent', 'parent', phone=self.PHONE)
        link_users('lt_teacher', 'lt_parent')
        access = login(self.client, 'lt_teacher')

        resp = self.client.get('/api/v1/auth/me/', HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(resp.status_code, 200)
        linked = resp.json()['linked_accounts']
        self.assertEqual(len(linked), 1)
        self.assertEqual(linked[0]['username'], 'lt_parent')
        self.assertEqual(linked[0]['role'], 'parent')

    def test_no_phone_means_no_linked_accounts(self):
        register(self.client, 'np_user', 'teacher')  # phone berilmagan
        access = login(self.client, 'np_user')
        resp = self.client.get('/api/v1/auth/me/', HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(resp.json()['linked_accounts'], [])

    def test_different_phone_not_linked(self):
        register(self.client, 'dp_a', 'teacher', phone='+998900000001')
        register(self.client, 'dp_b', 'teacher', phone='+998900000002')
        access = login(self.client, 'dp_a')
        resp = self.client.get('/api/v1/auth/me/', HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(resp.json()['linked_accounts'], [])

    def test_linked_accounts_not_leaked_via_general_user_serializer(self):
        """Umumiy UserSerializer (boshqa foydalanuvchini ko'rsatishda ishlatiladigan
        joylarda — kurs/dars/chat va h.k.) linked_accounts maydonini chiqarmasligi
        kerak — bu faqat MeSerializer'da (/auth/me/) bor."""
        from .serializers import UserSerializer

        register(self.client, 'leak_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'leak_parent', 'parent', phone=self.PHONE)
        other = User.objects.get(username='leak_parent')

        self.assertNotIn('linked_accounts', UserSerializer(other).data)


class SwitchAccountTests(APITestCase):
    """Bir xil telefon raqamidagi rol-akkauntlar orasida parolsiz o'tish
    (`POST /auth/switch/<id>/`) — token joriy sessiyadan olinadi, parol
    qayta so'ralmaydi."""

    PHONE = '+998901234567'

    def test_switch_to_linked_account_succeeds(self):
        from rest_framework_simplejwt.tokens import AccessToken

        register(self.client, 'sw_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sw_parent', 'parent', phone=self.PHONE)
        link_users('sw_teacher', 'sw_parent')
        access = login(self.client, 'sw_teacher')
        parent = User.objects.get(username='sw_parent')

        resp = self.client.post(
            f'/api/v1/auth/switch/{parent.pk}/', HTTP_AUTHORIZATION=f'Bearer {access}',
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn('access', body)
        self.assertIn('refresh', body)
        self.assertEqual(body['user']['username'], 'sw_parent')
        self.assertEqual(str(AccessToken(body['access'])['user_id']), str(parent.pk))

    def test_switch_new_access_token_authenticates_as_target(self):
        register(self.client, 'sw2_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sw2_parent', 'parent', phone=self.PHONE)
        link_users('sw2_teacher', 'sw2_parent')
        access = login(self.client, 'sw2_teacher')
        parent = User.objects.get(username='sw2_parent')

        switch = self.client.post(
            f'/api/v1/auth/switch/{parent.pk}/', HTTP_AUTHORIZATION=f'Bearer {access}',
        )
        new_access = switch.json()['access']
        me = self.client.get('/api/v1/auth/me/', HTTP_AUTHORIZATION=f'Bearer {new_access}')
        self.assertEqual(me.json()['username'], 'sw2_parent')

    def test_switch_to_unlinked_account_rejected(self):
        register(self.client, 'sw_a', 'teacher', phone='+998900000001')
        register(self.client, 'sw_b', 'teacher', phone='+998900000002')
        access = login(self.client, 'sw_a')
        other = User.objects.get(username='sw_b')

        resp = self.client.post(
            f'/api/v1/auth/switch/{other.pk}/', HTTP_AUTHORIZATION=f'Bearer {access}',
        )
        self.assertEqual(resp.status_code, 403)

    def test_switch_to_nonexistent_account_rejected(self):
        """Mavjud bo'lmagan id ham "bog'lanmagan" sifatida rad etiladi (403) —
        404 bilan farqlash orqali akkaunt mavjudligini oshkor qilmaslik uchun."""
        import uuid

        register(self.client, 'sw_lone', 'teacher', phone=self.PHONE)
        access = login(self.client, 'sw_lone')

        resp = self.client.post(
            f'/api/v1/auth/switch/{uuid.uuid4()}/', HTTP_AUTHORIZATION=f'Bearer {access}',
        )
        self.assertEqual(resp.status_code, 403)

    def test_switch_requires_auth(self):
        register(self.client, 'sw_noauth', 'teacher', phone=self.PHONE)
        target = User.objects.get(username='sw_noauth')
        resp = self.client.post(f'/api/v1/auth/switch/{target.pk}/')
        self.assertEqual(resp.status_code, 401)

    def test_switch_is_recorded_in_target_login_history(self):
        register(self.client, 'sw_hist_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sw_hist_parent', 'parent', phone=self.PHONE)
        link_users('sw_hist_teacher', 'sw_hist_parent')
        access = login(self.client, 'sw_hist_teacher')
        parent = User.objects.get(username='sw_hist_parent')

        self.client.post(f'/api/v1/auth/switch/{parent.pk}/', HTTP_AUTHORIZATION=f'Bearer {access}')

        parent_access = login(self.client, 'sw_hist_parent')
        history = self.client.get(
            '/api/v1/auth/logins/', HTTP_AUTHORIZATION=f'Bearer {parent_access}',
        )
        self.assertEqual(history.status_code, 200)
        self.assertGreaterEqual(len(history.json()), 1)


class SwitchRoleTests(APITestCase):
    """Ro'yxatdan o'tishsiz rolga o'tish (`POST /auth/switch-role/`) — agar
    shu telefon raqamida o'sha rol hali mavjud bo'lmasa, avtomatik yaratiladi."""

    PHONE = '+998907654321'

    def auth(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def switch_role(self, role):
        return self.client.post('/api/v1/auth/switch-role/', {'role': role}, format='json')

    def test_teacher_auto_provisions_missing_parent_role(self):
        register(self.client, 'srt_teacher', 'teacher', phone=self.PHONE)
        self.auth(login(self.client, 'srt_teacher'))
        self.assertFalse(User.objects.filter(phone=self.PHONE, role='parent').exists())

        resp = self.switch_role('parent')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['user']['role'], 'parent')
        self.assertEqual(body['user']['phone'], self.PHONE)
        self.assertTrue(User.objects.filter(phone=self.PHONE, role='parent').exists())

    def test_auto_provisioned_teacher_is_approved_immediately(self):
        register(self.client, 'srp_parent', 'parent', phone=self.PHONE)
        self.auth(login(self.client, 'srp_parent'))

        resp = self.switch_role('teacher')
        self.assertEqual(resp.status_code, 200)
        new_teacher = User.objects.get(phone=self.PHONE, role='teacher')
        self.assertTrue(new_teacher.is_approved)

    def test_switching_to_existing_role_reuses_same_account(self):
        register(self.client, 'sre_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sre_parent', 'parent', phone=self.PHONE)
        existing_parent_id = User.objects.get(username='sre_parent').pk
        link_users('sre_teacher', 'sre_parent')
        self.auth(login(self.client, 'sre_teacher'))

        resp = self.switch_role('parent')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['user']['id'], str(existing_parent_id))
        self.assertEqual(User.objects.filter(phone=self.PHONE, role='parent').count(), 1)

    def test_native_student_cannot_open_other_roles(self):
        register(self.client, 'srs_student', 'student', phone=self.PHONE)
        self.auth(login(self.client, 'srs_student'))

        for role in ('teacher', 'parent'):
            self.assertEqual(self.switch_role(role).status_code, 403)
        self.assertFalse(User.objects.filter(phone=self.PHONE).exclude(username='srs_student').exists())

    def test_student_opened_from_teacher_can_go_back_and_open_parent(self):
        register(self.client, 'srb_teacher', 'teacher', phone=self.PHONE)
        self.auth(login(self.client, 'srb_teacher'))
        resp = self.switch_role('student')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.data['user']['role'], 'student')

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
        back = self.switch_role('teacher')
        self.assertEqual(back.status_code, 200, back.content)
        self.assertEqual(back.data['user']['username'], 'srb_teacher')

    def test_student_switches_to_an_existing_role_instead_of_creating_a_second_one(self):
        register(self.client, 'sre2_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sre2_student', 'student', phone=self.PHONE)
        link_users('sre2_student', 'sre2_teacher')
        self.auth(login(self.client, 'sre2_student'))

        resp = self.switch_role('teacher')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.data['user']['username'], 'sre2_teacher')
        self.assertEqual(User.objects.filter(phone=self.PHONE, role='teacher').count(), 1)

    def test_student_without_a_phone_gets_a_clear_400(self):
        register(self.client, 'srnp_student', 'student')
        self.auth(login(self.client, 'srnp_student'))
        resp = self.switch_role('teacher')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('role', resp.data['error']['details'])

    def test_me_lists_the_roles_that_can_still_be_opened(self):
        register(self.client, 'ar_teacher', 'teacher', phone=self.PHONE)
        self.auth(login(self.client, 'ar_teacher'))
        me = self.client.get('/api/v1/auth/me/').data
        self.assertEqual((me['available_roles'], me['role_switch_blocked']), (['parent', 'student'], None))
        resp = self.switch_role('student')
        self.auth(resp.data['access'])
        me = self.client.get('/api/v1/auth/me/').data
        self.assertEqual(me['available_roles'], ['parent'])
        self.assertEqual([a['role'] for a in me['linked_accounts']], ['teacher'])

    def test_me_says_native_student_cannot_switch(self):
        register(self.client, 'arn_student', 'student', phone=self.PHONE)
        self.auth(login(self.client, 'arn_student'))
        me = self.client.get('/api/v1/auth/me/').data
        self.assertEqual((me['available_roles'], me['role_switch_blocked']), ([], 'student_not_allowed'))

    def test_me_says_the_phone_is_required_when_there_is_none(self):
        register(self.client, 'arnp_student', 'student')
        self.auth(login(self.client, 'arnp_student'))
        me = self.client.get('/api/v1/auth/me/').data
        self.assertEqual((me['available_roles'], me['role_switch_blocked']), ([], 'phone_required'))

    def test_cannot_switch_to_own_current_role(self):
        register(self.client, 'srown_teacher', 'teacher', phone=self.PHONE)
        self.auth(login(self.client, 'srown_teacher'))

        resp = self.switch_role('teacher')
        self.assertEqual(resp.status_code, 400)

    def test_rejects_invalid_role(self):
        register(self.client, 'srbad_teacher', 'teacher', phone=self.PHONE)
        self.auth(login(self.client, 'srbad_teacher'))

        resp = self.switch_role('super_admin')
        self.assertEqual(resp.status_code, 400)

    def test_requires_phone_number(self):
        register(self.client, 'srnophone_teacher', 'teacher')  # phone berilmagan
        self.auth(login(self.client, 'srnophone_teacher'))

        resp = self.switch_role('parent')
        self.assertEqual(resp.status_code, 400)

    def test_verified_email_replaces_phone_number(self):
        register(self.client, 'sremail_teacher', 'teacher')  # telefonsiz, email bilan
        User.objects.filter(username='sremail_teacher').update(email='Teach@Example.com', email_verified=True)
        self.auth(login(self.client, 'sremail_teacher'))

        resp = self.switch_role('parent')
        self.assertEqual(resp.status_code, 200)
        parent = User.objects.get(pk=resp.json()['user']['id'])
        self.assertEqual((parent.role, parent.email, parent.email_verified), ('parent', 'Teach@Example.com', True))
        self.assertFalse(parent.phone)

    def test_me_lists_available_roles_for_a_phoneless_user_with_verified_email(self):
        register(self.client, 'srme_teacher', 'teacher')
        self.auth(login(self.client, 'srme_teacher'))
        me = self.client.get('/api/v1/auth/me/').json()
        self.assertEqual((me['available_roles'], me['role_switch_blocked']), ([], 'phone_required'))  # kontakt yo'q
        User.objects.filter(username='srme_teacher').update(email='me@example.com', email_verified=True)
        me = self.client.get('/api/v1/auth/me/').json()
        self.assertEqual(sorted(me['available_roles']), ['parent', 'student'])
        self.assertIsNone(me['role_switch_blocked'])

    def test_unverified_email_is_not_enough(self):
        register(self.client, 'sremailu_teacher', 'teacher')
        User.objects.filter(username='sremailu_teacher').update(email='x@example.com', email_verified=False, email_exempt=False)
        self.auth(login(self.client, 'sremailu_teacher'))
        self.assertEqual(self.switch_role('parent').status_code, 400)

    def test_stranger_with_same_verified_email_is_not_taken_over(self):
        register(self.client, 'sremailx_teacher', 'teacher')
        register(self.client, 'sremailx_other', 'parent')
        User.objects.filter(username='sremailx_teacher').update(email='same@example.com', email_verified=True)
        User.objects.filter(username='sremailx_other').update(email='same@example.com', email_verified=True)
        self.auth(login(self.client, 'sremailx_teacher'))
        self.assertEqual(self.switch_role('parent').status_code, 409)

    def test_requires_auth(self):
        resp = self.client.post('/api/v1/auth/switch-role/', {'role': 'parent'}, format='json')
        self.assertEqual(resp.status_code, 401)

    def test_generated_username_is_unique_on_collision(self):
        register(self.client, 'srcol_teacher', 'teacher', phone=self.PHONE)
        # Avtomatik generatsiya qilinadigan nomni oldindan band qilib qo'yamiz.
        register(self.client, 'srcol_teacher_parent', 'parent', phone='+998900000009')
        self.auth(login(self.client, 'srcol_teacher'))

        resp = self.switch_role('parent')
        self.assertEqual(resp.status_code, 200)
        new_username = resp.json()['user']['username']
        self.assertNotEqual(new_username, 'srcol_teacher_parent')
        self.assertTrue(User.objects.filter(username=new_username, phone=self.PHONE).exists())

    def test_new_role_can_immediately_authenticate_with_returned_token(self):
        register(self.client, 'srauth_teacher', 'teacher', phone=self.PHONE)
        self.auth(login(self.client, 'srauth_teacher'))

        resp = self.switch_role('student')
        new_access = resp.json()['access']
        self.auth(new_access)  # APIClient.credentials() so'rov sarlavhasidan ustun — eski tokenni almashtiramiz
        me = self.client.get('/api/v1/auth/me/')
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()['role'], 'student')


class AccountLinkSecurityTests(APITestCase):
    """2026-11-13: telefon raqami bir xil bo'lishi akkauntlarni BOG'LAMAYDI (raqam tasdiqlanmaydi).
    Bog'lanish `switch-role` bilan ochilganda yoki boshqa akkaunt parolini kiritib (`POST /auth/account-links/`) paydo bo'ladi."""

    PHONE = '+998901112233'

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def auth(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def link(self, username, password=PASSWORD):
        return self.client.post('/api/v1/auth/account-links/', {'username': username, 'password': password}, format='json')

    def test_same_phone_alone_does_not_link_or_allow_switch(self):
        register(self.client, 'sec_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sec_parent', 'parent', phone=self.PHONE)
        teacher = User.objects.get(username='sec_teacher')
        self.auth(login(self.client, 'sec_parent'))

        self.assertEqual(self.client.get('/api/v1/auth/me/').data['linked_accounts'], [])
        self.assertEqual(self.client.post(f'/api/v1/auth/switch/{teacher.pk}/').status_code, 403)

    def test_switch_role_does_not_take_over_an_unlinked_account_with_the_same_phone(self):
        register(self.client, 'sec2_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sec2_parent', 'parent', phone=self.PHONE)
        self.auth(login(self.client, 'sec2_parent'))

        resp = self.client.post('/api/v1/auth/switch-role/', {'role': 'teacher'}, format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['error']['code'], 'account_exists')
        account = resp.data['error']['details']['account']
        self.assertEqual((account['username'], account['role']), ('sec2_teacher', 'teacher'))
        self.assertNotIn('access', resp.data)

    def test_changing_the_profile_phone_does_not_link(self):
        register(self.client, 'sec3_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sec3_parent', 'parent', phone='+998907777777')
        self.auth(login(self.client, 'sec3_parent'))
        self.client.patch('/api/v1/auth/me/', {'phone': self.PHONE}, format='json')

        self.assertEqual(self.client.get('/api/v1/auth/me/').data['linked_accounts'], [])

    def test_accounts_opened_by_switch_role_switch_back_and_forth_without_a_password(self):
        register(self.client, 'sec4_teacher', 'teacher', phone=self.PHONE)
        self.auth(login(self.client, 'sec4_teacher'))
        opened = self.client.post('/api/v1/auth/switch-role/', {'role': 'parent'}, format='json')
        self.assertEqual(opened.status_code, 200, opened.content)
        self.auth(opened.data['access'])
        back = self.client.post('/api/v1/auth/switch-role/', {'role': 'teacher'}, format='json')
        self.assertEqual((back.status_code, back.data['user']['username']), (200, 'sec4_teacher'))
        teacher_id = back.data['user']['id']
        self.auth(opened.data['access'])
        self.assertEqual(self.client.post(f'/api/v1/auth/switch/{teacher_id}/').status_code, 200)

    def test_link_with_the_right_password_then_switch_works(self):
        register(self.client, 'sec5_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sec5_parent', 'parent', phone=self.PHONE)
        teacher = User.objects.get(username='sec5_teacher')
        self.auth(login(self.client, 'sec5_parent'))

        resp = self.link('sec5_teacher')
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.data['account']['username'], 'sec5_teacher')
        self.assertEqual([a['username'] for a in resp.data['linked_accounts']], ['sec5_teacher'])
        self.assertEqual(self.client.post(f'/api/v1/auth/switch/{teacher.pk}/').status_code, 200)
        # ikkala tomondan ham ko'rinadi
        self.auth(login(self.client, 'sec5_teacher'))
        self.assertEqual([a['username'] for a in self.client.get('/api/v1/auth/me/').data['linked_accounts']], ['sec5_parent'])

    def test_after_account_exists_the_user_links_with_password_and_switch_role_works(self):
        register(self.client, 'sec6_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sec6_parent', 'parent', phone=self.PHONE)
        self.auth(login(self.client, 'sec6_parent'))
        self.assertEqual(self.client.post('/api/v1/auth/switch-role/', {'role': 'teacher'}, format='json').status_code, 409)
        self.assertEqual(self.link('sec6_teacher').status_code, 201)
        resp = self.client.post('/api/v1/auth/switch-role/', {'role': 'teacher'}, format='json')
        self.assertEqual((resp.status_code, resp.data['user']['username']), (200, 'sec6_teacher'))

    def test_wrong_password_and_unknown_username_give_the_same_400(self):
        register(self.client, 'sec7_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sec7_parent', 'parent', phone=self.PHONE)
        self.auth(login(self.client, 'sec7_parent'))

        wrong = self.link('sec7_teacher', 'NotThePassword1!')
        unknown = self.link('no_such_user_xyz')
        self.assertEqual((wrong.status_code, unknown.status_code), (400, 400))
        self.assertEqual(wrong.data['error']['details'], unknown.data['error']['details'])
        self.assertEqual(self.client.get('/api/v1/auth/me/').data['linked_accounts'], [])

    def test_repeated_wrong_passwords_get_blocked(self):
        register(self.client, 'sec8_teacher', 'teacher', phone=self.PHONE)
        register(self.client, 'sec8_parent', 'parent', phone=self.PHONE)
        self.auth(login(self.client, 'sec8_parent'))

        for _ in range(5):
            self.assertEqual(self.link('sec8_teacher', 'bad-pass-1').status_code, 400)
        self.assertEqual(self.link('sec8_teacher', PASSWORD).status_code, 429)

    def test_cannot_link_own_account_same_role_admin_or_two_factor_account(self):
        register(self.client, 'sec9_parent', 'parent', phone=self.PHONE)
        register(self.client, 'sec9_parent2', 'parent', phone=self.PHONE)
        register(self.client, 'sec9_teacher', 'teacher', phone=self.PHONE)
        User.objects.filter(username='sec9_teacher').update(two_factor_enabled=True)
        admin = User(username='sec9_admin', role='admin')
        admin.set_password(PASSWORD)
        admin.save()
        self.auth(login(self.client, 'sec9_parent'))

        self.assertEqual(self.link('sec9_parent').status_code, 400)
        self.assertEqual(self.link('sec9_parent2').status_code, 400)  # shu rolda allaqachon o'zi bor
        self.assertEqual(self.link('sec9_admin').status_code, 400)
        two_factor = self.link('sec9_teacher')
        self.assertEqual((two_factor.status_code, two_factor.data['error']['code']), (400, 'two_factor_enabled'))
        self.assertEqual(self.client.get('/api/v1/auth/me/').data['linked_accounts'], [])

    def test_linking_requires_login(self):
        self.assertEqual(self.link('anyone').status_code, 401)

    def test_data_migration_links_accounts_opened_by_switch_role(self):
        import importlib

        from django.apps import apps as django_apps

        from apps.core import audit

        a = User.objects.create(username='mig_a', role='teacher', phone=self.PHONE)
        b = User.objects.create(username='mig_b', role='parent', phone=self.PHONE)
        c = User.objects.create(username='mig_c', role='student', phone=self.PHONE)
        stranger = User.objects.create(username='mig_x', role='student', phone=self.PHONE)
        audit.record(action='auth.role_auto_provisioned', actor=a, target=b)
        audit.record(action='auth.role_auto_provisioned', actor=b, target=c)
        importlib.import_module('apps.accounts.migrations.0026_user_link_group').backfill_from_audit(django_apps, None)

        for user in (a, b, c, stranger):
            user.refresh_from_db()
        self.assertTrue(a.link_group and a.link_group == b.link_group == c.link_group)
        self.assertIsNone(stranger.link_group)


class TeacherVideoStatsTests(APITestCase):
    """Admin panel > Storage — `GET /api/v1/auth/teachers/video-stats/`."""

    def setUp(self):
        self.admin = User.objects.create_user(username='vs_admin', password=PASSWORD, role=User.Role.ADMIN)
        self.teacher1 = User.objects.create_user(username='vs_teacher1', password=PASSWORD, role=User.Role.TEACHER)
        self.teacher2 = User.objects.create_user(username='vs_teacher2', password=PASSWORD, role=User.Role.TEACHER)
        self.course1 = Course.objects.create(teacher=self.teacher1, title='Kurs 1', is_active=True)
        self.course2 = Course.objects.create(teacher=self.teacher2, title='Kurs 2', is_active=True)

    def auth_admin(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "vs_admin")}')

    def _lesson(self, course):
        return Lesson.objects.create(
            course=course, starts_at=timezone.now(), status=Lesson.Status.FINISHED,
        )

    def test_only_completed_recordings_counted_per_teacher(self):
        lesson1 = self._lesson(self.course1)
        lesson2 = self._lesson(self.course1)
        lesson3 = self._lesson(self.course2)
        LessonRecording.objects.create(lesson=lesson1, status=LessonRecording.Status.COMPLETED)
        LessonRecording.objects.create(lesson=lesson2, status=LessonRecording.Status.COMPLETED)
        # Hali tugallanmagan yozuv — hisoblanmasligi kerak.
        LessonRecording.objects.create(lesson=lesson3, status=LessonRecording.Status.RECORDING)

        self.auth_admin()
        resp = self.client.get('/api/v1/auth/teachers/video-stats/')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['total_videos'], 2)
        rows = {row['teacher_id']: row['video_count'] for row in data['teachers']}
        self.assertEqual(rows[str(self.teacher1.id)], 2)
        self.assertNotIn(str(self.teacher2.id), rows)

    def test_non_admin_forbidden(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login(self.client, "vs_teacher1")}')
        resp = self.client.get('/api/v1/auth/teachers/video-stats/')
        self.assertEqual(resp.status_code, 403)
