"""Sertifikatni tekshirish: yuklash (issuer/yil), admin tasdiqlash/rad etish, bildirishnoma, ko'rinish qoidalari."""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from apps.notifications.models import NotificationRecipient

from .models import TeacherCertificate, User
from .tests_sms_flows import make


def pdf(name='c.pdf'):
    return SimpleUploadedFile(name, b'%PDF-1.4 test', content_type='application/pdf')


@override_settings(CERTIFICATES_AUTO_VERIFY=False)  # admin tasdig'i rejimi (avtomatik tasdiqlash o'chirilganda)
class CertificateReviewTests(APITestCase):
    def setUp(self):
        self.teacher = make('cert_t', role=User.Role.TEACHER)
        self.admin = make('cert_admin', role=User.Role.ADMIN)
        self.student = make('cert_s')
        self.t = APIClient()
        self.t.force_authenticate(self.teacher)
        self.a = APIClient()
        self.a.force_authenticate(self.admin)

    def upload(self, **extra):
        return self.t.post('/api/v1/auth/me/certificates/', {'file': pdf(), 'title': 'IELTS 6.5', **extra}, format='multipart')

    def test_upload_stores_issuer_year_and_starts_pending(self):
        response = self.upload(issuer='British Council', issued_year=2026)
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual((data['status'], data['verified'], data['issuer'], data['issued_year']), ('pending', False, 'British Council', 2026))
        self.assertEqual(data['reject_reason'], '')

    def test_bad_year_rejected(self):
        self.assertEqual(self.upload(issued_year=1800).status_code, 400)

    def test_teacher_cannot_self_verify(self):
        response = self.upload(status='verified', verified=True)
        self.assertEqual(response.json()['status'], 'pending')

    def test_admin_notified_of_new_certificate(self):
        self.upload()
        self.assertTrue(NotificationRecipient.objects.filter(user=self.admin, notification__kind='certificate_pending').exists())

    def test_admin_lists_pending_with_owner(self):
        self.upload()
        data = self.a.get('/api/v1/admin/certificates/?status=pending').json()
        rows = data['results'] if isinstance(data, dict) else data
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['owner']['username'], 'cert_t')

    def test_verify_flow_and_notification(self):
        cert_id = self.upload().json()['id']
        with self.captureOnCommitCallbacks(execute=True):
            response = self.a.post(f'/api/v1/admin/certificates/{cert_id}/verify/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json()['status'], response.json()['verified']), ('verified', True))
        self.assertIsNotNone(TeacherCertificate.objects.get(pk=cert_id).verified_at)
        note = NotificationRecipient.objects.get(user=self.teacher, notification__kind='certificate_verified').notification
        self.assertEqual((note.link_type, note.link_id), ('certificate', cert_id))

    def test_reject_requires_reason_and_notifies(self):
        cert_id = self.upload().json()['id']
        self.assertEqual(self.a.post(f'/api/v1/admin/certificates/{cert_id}/reject/', {}).status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.a.post(f'/api/v1/admin/certificates/{cert_id}/reject/', {'reason': 'Fayl o‘qilmaydi'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json()['status'], response.json()['reject_reason']), ('rejected', 'Fayl o‘qilmaydi'))
        self.assertTrue(NotificationRecipient.objects.filter(user=self.teacher, notification__kind='certificate_rejected').exists())

    def test_pressing_the_button_twice_tells_the_teacher_once(self):
        """Qayta bosish ikkinchi xabar yubormaydi: sertifikat qarori ham, o'qituvchini tasdiqlash ham."""
        cert_id = self.upload().json()['id']
        User.objects.filter(pk=self.teacher.pk).update(is_approved=False)
        steps = (
            (f'/api/v1/admin/certificates/{cert_id}/verify/', {}, 'certificate_verified'),
            (f'/api/v1/admin/certificates/{cert_id}/reject/', {'reason': 'Xira'}, 'certificate_rejected'),
            (f'/api/v1/auth/teachers/{self.teacher.pk}/approve/', {}, 'teacher_approved'),
        )
        for url, data, kind in steps:
            for _attempt in range(2):
                with self.captureOnCommitCallbacks(execute=True):
                    self.assertEqual(self.a.post(url, data, format='json').status_code, 200, url)
            self.assertEqual(NotificationRecipient.objects.filter(user=self.teacher, notification__kind=kind).count(), 1, kind)

    def test_a_long_reason_is_refused_not_cut(self):
        cert_id = self.upload().json()['id']
        response = self.a.post(f'/api/v1/admin/certificates/{cert_id}/reject/', {'reason': 'x' * 1001}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_only_admin_can_review(self):
        cert_id = self.upload().json()['id']
        self.assertEqual(self.t.post(f'/api/v1/admin/certificates/{cert_id}/verify/').status_code, 403)
        self.assertEqual(self.t.get('/api/v1/admin/certificates/').status_code, 403)

    def test_students_see_only_verified_owner_sees_all(self):
        first = self.upload().json()['id']
        self.upload()
        self.a.post(f'/api/v1/admin/certificates/{first}/verify/')
        own = self.t.get('/api/v1/auth/me/').json()['certificates']
        self.assertEqual(len(own), 2)
        viewer = APIClient()
        viewer.force_authenticate(self.student)
        from .serializers import UserSerializer
        from rest_framework.test import APIRequestFactory

        request = APIRequestFactory().get('/')
        request.user = self.student
        shown = UserSerializer(self.teacher, context={'request': request}).data['certificates']
        self.assertEqual([c['id'] for c in shown], [first])


class CertificateDefaultTests(APITestCase):
    """2026-11-10: odatiy holatda sertifikat yuklangan zahoti tasdiqlangan ("Tekshirilmoqda" yo'q)."""

    def test_upload_is_verified_at_once(self):
        teacher = make('cert_default_t', role=User.Role.TEACHER)
        client = APIClient()
        client.force_authenticate(teacher)
        data = client.post('/api/v1/auth/me/certificates/', {'file': pdf(), 'title': 'IELTS'}, format='multipart').json()
        self.assertEqual((data['status'], data['verified']), ('verified', True))
        self.assertTrue(TeacherCertificate.objects.get(pk=data['id']).verified_at)
