"""Boshqa odamning akkauntida bor emailni ro'yxatdan o'tishda, profilda va email almashtirishda ishlatib bo'lmaydi (bir odamning rol-akkauntlari bitta emailda qoladi)."""
import uuid

from django.core import mail
from django.test import RequestFactory

from apps.accounts import services
from apps.accounts.models import User

from .tests_email_auth import EMAIL, PASSWORD, EmailCase, details, make, mailed_code


class UniqueEmailTests(EmailCase):
    def test_a_taken_email_cannot_get_a_registration_code(self):
        make('owner', email=EMAIL, email_verified=True)
        resp = self.post('register/email/request', {'email': EMAIL})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('email', details(resp))

    def test_case_does_not_matter(self):
        make('owner', email=EMAIL, email_verified=True)
        self.assertEqual(self.post('register/email/request', {'email': EMAIL.upper()}).status_code, 400)

    def test_registration_with_a_taken_email_is_refused_even_with_a_valid_token(self):
        token = self.verified_token()  # kod yuborilgan paytda email bo'sh edi
        make('owner', email=EMAIL, email_verified=True)  # keyin boshqa odam band qildi
        resp = self.post('register', self.register_payload(email=EMAIL, email_token=token))
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(User.objects.filter(username='ali01').count(), 0)

    def test_an_unverified_squatter_is_released_when_the_real_owner_verifies(self):
        squatter = make('squatter', email=EMAIL)  # tasdiqlanmagan, birovning emailini yozib qo'ygan
        token = self.verified_token()
        resp = self.post('register', self.register_payload(email=EMAIL, email_token=token))
        self.assertEqual(resp.status_code, 201, resp.content)
        squatter.refresh_from_db()
        self.assertEqual(squatter.email, '')
        self.assertEqual(User.objects.get(username='ali01').email, EMAIL)

    def test_profile_cannot_take_an_email_used_by_another_account(self):
        make('owner', email=EMAIL, email_verified=True)
        other = make('other')
        self.client.force_authenticate(other)
        resp = self.client.patch('/api/v1/auth/me/', {'email': EMAIL.upper()}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('email', details(resp))
        other.refresh_from_db()
        self.assertEqual(other.email, '')

    def test_profile_keeps_working_with_ones_own_email(self):
        me = make('me', email=EMAIL, email_verified=True)
        self.client.force_authenticate(me)
        resp = self.client.patch('/api/v1/auth/me/', {'email': EMAIL, 'city': 'Toshkent'}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_email_change_request_for_a_taken_email_sends_no_code(self):
        make('owner', email=EMAIL, email_verified=True)
        other = make('other')
        self.client.force_authenticate(other)
        resp = self.client.post('/api/v1/auth/me/email/request/', {'email': EMAIL, 'password': PASSWORD}, format='json')
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(len(mail.outbox), 0)

    def test_email_change_confirm_is_refused_if_the_email_was_taken_meanwhile(self):
        other = make('other')
        self.client.force_authenticate(other)
        self.assertEqual(self.client.post('/api/v1/auth/me/email/request/', {'email': EMAIL, 'password': PASSWORD}, format='json').status_code, 200)
        code = mailed_code()
        make('owner', email=EMAIL, email_verified=True)
        resp = self.client.post('/api/v1/auth/me/email/confirm/', {'email': EMAIL, 'code': code}, format='json')
        self.assertEqual(resp.status_code, 400, resp.content)
        other.refresh_from_db()
        self.assertEqual(other.email, '')

    def test_the_same_persons_role_accounts_share_one_email(self):
        group = uuid.uuid4()
        teacher = make('teach', role=User.Role.TEACHER, email=EMAIL, email_verified=True, link_group=group)
        parent = make('teach_parent', role=User.Role.PARENT, link_group=group)
        self.client.force_authenticate(parent)  # bir odamning ikkinchi akkaunti shu emailni qo'sha oladi
        resp = self.client.post('/api/v1/auth/me/email/request/', {'email': EMAIL}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(self.post('register/email/request', {'email': EMAIL}).status_code, 400)  # begona esa yo'q
        teacher.refresh_from_db()
        self.assertEqual(teacher.email, EMAIL)

    def test_an_unlinked_account_of_another_person_cannot_use_it(self):
        make('teach', role=User.Role.TEACHER, email=EMAIL, email_verified=True, link_group=uuid.uuid4())
        stranger = make('stranger', role=User.Role.PARENT, link_group=uuid.uuid4())
        self.client.force_authenticate(stranger)
        resp = self.client.patch('/api/v1/auth/me/', {'email': EMAIL}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_a_new_role_account_keeps_the_email_of_the_same_person(self):
        teacher = make('teach', role=User.Role.TEACHER, email=EMAIL, email_verified=True, phone='+998901112233')
        request = RequestFactory().post('/')
        target = services.switch_or_provision_role(current_user=teacher, role=User.Role.PARENT, request=request)
        self.assertEqual((target.email, target.email_verified), (EMAIL, True))
        self.assertEqual(target.link_group, teacher.link_group)
