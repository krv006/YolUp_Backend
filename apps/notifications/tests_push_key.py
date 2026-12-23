"""Web push VAPID kaliti env'da PEM ko'rinishida ham, base64 ko'rinishida ham ishlaydi.

2026-12-24, production loglari: "web push failed ... Could not deserialize key data" — `pywebpush` satrni base64 deb
o'qiydi, PEM matni bilan bironta ham push ketmaydi. Bu yerda kutubxonaning o'zi ishlaydi, faqat tarmoq soxtalashtirilgan.
"""
import base64
import os
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.test import TestCase, override_settings

from apps.accounts.models import User

from . import services


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()


def server_keys() -> dict:
    """Bitta server kaliti, `.env` da uchraydigan uch xil yozilishda."""
    key = ec.generate_private_key(ec.SECP256R1())
    plain = serialization.NoEncryption()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, plain).decode()
    der = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, plain)
    return {'pem': pem, 'pem bir qatorda': pem.replace('\n', '\\n'), 'base64': b64(der)}


class WebPushKeyTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username='wp_admin', password='x', role=User.Role.ADMIN)
        self.student = User.objects.create_user(username='wp_student', password='x', role=User.Role.STUDENT)
        browser = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        services.save_push_subscription(
            user=self.student, endpoint='https://push.example/key', p256dh=b64(browser), auth=b64(os.urandom(16)))

    def test_every_key_format_reaches_the_push_server(self):
        for name, key in server_keys().items():
            with self.subTest(format=name), override_settings(VAPID_PRIVATE_KEY=key):
                with mock.patch.object(services.NoRedirectSession, 'post') as post:
                    post.return_value = mock.Mock(status_code=201)
                    with self.captureOnCommitCallbacks(execute=True):
                        services.send_notification(
                            sender=self.admin, description='salom', target_type='user', user_id=self.student.id)
                self.assertEqual(post.call_count, 1)
