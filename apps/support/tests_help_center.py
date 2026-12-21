"""Yordam markazi (2026-11-29): murojaat raqami/mavzu/navbat/o'qilmagan/baho, fayl biriktirish, sozlamalar, maqola bahosi, push sarlavhasi."""
import json
import shutil
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.notifications.models import Notification, NotificationRecipient
from apps.notifications.serializers import NotificationSerializer

from .models import HelpArticleFeedback, HelpConfig, HelpVideo, SupportAttachment, SupportTicket

PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 50
TMP = tempfile.mkdtemp()


def api(user=None):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


@override_settings(MEDIA_ROOT=TMP)
class HelpCenterTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user(username='hc_u', password='x', role='student')
        self.other = User.objects.create_user(username='hc_o', password='x', role='teacher')
        self.admin = User.objects.create_user(username='hc_a', password='x', role='admin')

    def create(self, user=None, **extra):
        payload = {'subject': 'Kira olmayapman', 'message': 'Parol ishlamayapti', **extra}
        return api(user or self.user).post('/api/v1/support/tickets/', payload, format='json')

    # ── raqam, mavzu, qurilma ──
    def test_numbers_are_sequential_and_category_defaults_to_tech(self):
        first, second = self.create().json(), self.create(category='payments').json()
        self.assertEqual((first['number'], second['number']), (1001, 1002))
        self.assertEqual((first['category'], second['category']), ('tech', 'payments'))

    def test_invalid_category_is_rejected(self):
        self.assertEqual(self.create(category='nope').status_code, 400)

    def test_device_info_is_saved_filtered_and_shown_to_staff_only(self):
        info = {'user_agent': 'UA', 'platform': 'macOS', 'secret': 'x', 'screen': '1440x900'}
        ticket = self.create(device_info=json.dumps(info)).json()
        self.assertNotIn('device_info', api(self.user).get(f"/api/v1/support/tickets/{ticket['id']}/").json())
        saved = api(self.admin).get(f"/api/v1/support/tickets/{ticket['id']}/").json()['device_info']
        self.assertEqual(saved, {'user_agent': 'UA', 'platform': 'macOS', 'screen': '1440x900'})
        self.assertEqual(self.create(device_info='not json').status_code, 400)

    # ── navbat ──
    def test_queue_position_counts_only_unanswered_open_tickets(self):
        a, b = self.create().json(), self.create(self.other).json()
        listed = {t['id']: t for t in api(self.user).get('/api/v1/support/tickets/').json()}
        self.assertEqual((listed[a['id']]['queue_position'], listed[a['id']]['queue_minutes']), (1, 10))
        self.assertEqual(api(self.other).get(f"/api/v1/support/tickets/{b['id']}/").json()['queue_position'], 2)
        api(self.admin).post(f"/api/v1/support/tickets/{a['id']}/reply/", {'message': 'Salom'}, format='json')
        self.assertIsNone(api(self.user).get(f"/api/v1/support/tickets/{a['id']}/").json()['queue_position'])
        self.assertEqual(api(self.other).get(f"/api/v1/support/tickets/{b['id']}/").json()['queue_position'], 1)

    # ── o'qilmagan ──
    def test_unread_turns_on_after_staff_reply_and_off_when_owner_opens(self):
        ticket = self.create().json()
        self.assertFalse(api(self.user).get('/api/v1/support/tickets/').json()[0]['unread'])
        api(self.admin).post(f"/api/v1/support/tickets/{ticket['id']}/reply/", {'message': 'Salom'}, format='json')
        self.assertTrue(api(self.user).get('/api/v1/support/tickets/').json()[0]['unread'])
        self.assertFalse(api(self.admin).get('/api/v1/support/tickets/?all=1').json()[0]['unread'])  # egasi emas
        opened = api(self.user).get(f"/api/v1/support/tickets/{ticket['id']}/").json()
        self.assertFalse(opened['unread'])
        self.assertFalse(api(self.user).get('/api/v1/support/tickets/').json()[0]['unread'])

    # ── baho ──
    def close(self, ticket):
        api(self.user).post(f"/api/v1/support/tickets/{ticket['id']}/close/")

    def test_rating_rules(self):
        ticket = self.create().json()
        url = f"/api/v1/support/tickets/{ticket['id']}/rate/"
        self.assertIsNone(ticket['rating'])
        body = {'stars': 4, 'tags': ['fast', 'solved'], 'comment': 'Rahmat'}
        self.assertEqual(api(self.user).post(url, body, format='json').status_code, 400)  # hali yopilmagan
        self.close(ticket)
        self.assertEqual(api(self.admin).post(url, body, format='json').status_code, 403)  # egasi emas
        for bad in ({'stars': 0}, {'stars': 6}, {'stars': '4'}, {'stars': True}, {'stars': 3, 'tags': ['xx']}, {'stars': 3, 'comment': 'x' * 501}):
            self.assertEqual(api(self.user).post(url, bad, format='json').status_code, 400, bad)
        done = api(self.user).post(url, body, format='json')
        self.assertEqual(done.status_code, 200)
        self.assertEqual(done.json()['rating'], {'stars': 4, 'tags': ['fast', 'solved'], 'comment': 'Rahmat'})
        self.assertEqual(api(self.user).post(url, body, format='json').status_code, 400)  # ikkinchi marta yo'q

    # ── fayl biriktirish ──
    def upload(self, url, files, **data):
        return api(self.user).post(url, {'subject': 'Rasm', 'message': 'Mana', **data, 'attachments': files}, format='multipart')

    def test_create_with_attachments_and_protected_download(self):
        response = self.upload('/api/v1/support/tickets/', [SimpleUploadedFile('xato.png', PNG, 'image/png')])
        self.assertEqual(response.status_code, 201)
        item = response.json()['messages'][0]['attachments'][0]
        self.assertEqual((item['name'], item['mime'], item['size']), ('xato.png', 'image/png', len(PNG)))
        self.assertTrue(item['url'].startswith('/api/v1/support/attachments/'))
        got = api(self.user).get(item['url'])
        self.assertEqual((got.status_code, b''.join(got.streaming_content)), (200, PNG))
        self.assertEqual(got['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(api(self.admin).get(item['url']).status_code, 200)
        # `createsuperuser` bilan yaratilgan hisob (roli standart "student") ham support xodimi (2026-12-05)
        root = User.objects.create_superuser(username='root_su', password='x')
        self.assertEqual(root.role, User.Role.STUDENT)
        self.assertEqual(api(root).get(item['url']).status_code, 200)
        self.assertEqual(api(self.other).get(item['url']).status_code, 403)
        self.assertEqual(api().get(item['url']).status_code, 401)
        stored = SupportAttachment.objects.get().file.name
        self.assertTrue(stored.startswith('support_files/') and 'xato' not in stored)  # asl nom saqlanmaydi, yopiq papka

    def test_reply_accepts_attachments_from_both_sides(self):
        ticket = self.create().json()
        url = f"/api/v1/support/tickets/{ticket['id']}/reply/"
        pdf = SimpleUploadedFile('chek.pdf', b'%PDF-1.4 test', 'application/pdf')
        reply = api(self.user).post(url, {'message': 'Chek', 'attachments': [pdf]}, format='multipart')
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json()['messages'][-1]['attachments'][0]['mime'], 'application/pdf')

    def test_attachment_validation(self):
        url = '/api/v1/support/tickets/'
        bad_type = self.upload(url, [SimpleUploadedFile('a.exe', b'MZ', 'application/octet-stream')])
        fake = self.upload(url, [SimpleUploadedFile('a.png', b'not a png at all', 'image/png')])
        big = self.upload(url, [SimpleUploadedFile('a.png', PNG + b'0' * (11 * 1024 * 1024), 'image/png')])
        many = self.upload(url, [SimpleUploadedFile(f'{i}.png', PNG, 'image/png') for i in range(6)])
        for response in (bad_type, fake, big, many):
            self.assertEqual(response.status_code, 400)
            self.assertIn('attachments', response.json()['error']['details'])
        self.assertEqual(SupportTicket.objects.count(), 0)  # xato bo'lsa murojaat ham yaratilmaydi
        HelpConfig.objects.update(attachments_max_mb=0)
        self.assertEqual(self.upload(url, [SimpleUploadedFile('a.png', PNG, 'image/png')]).status_code, 400)

    # ── sozlamalar ──
    def test_config_is_public_and_follows_admin_settings(self):
        body = api().get('/api/v1/help/config/').json()
        self.assertEqual(body['attachments'], {'max_mb': 10, 'max_files': 5})
        self.assertEqual((body['reply_minutes'], body['telegram']), (10, ''))
        HelpConfig.objects.update(telegram='@yolup_support', telegram_url='https://t.me/yolup_support', phone='+998 71 200 00 00', online_mode='on')
        body = api().get('/api/v1/help/config/').json()
        self.assertEqual((body['telegram'], body['phone'], body['online']), ('@yolup_support', '+998 71 200 00 00', True))
        HelpConfig.objects.update(online_mode='off')
        self.assertFalse(api().get('/api/v1/help/config/').json()['online'])

    def test_online_follows_working_hours_in_auto_mode(self):
        from datetime import datetime
        from unittest import mock
        from zoneinfo import ZoneInfo

        tz = ZoneInfo('Asia/Tashkent')
        for moment, expected in (
            (datetime(2026, 11, 30, 10, 0, tzinfo=tz), True),    # dushanba 10:00
            (datetime(2026, 11, 30, 22, 0, tzinfo=tz), False),   # kech
            (datetime(2026, 11, 29, 12, 0, tzinfo=tz), False),   # yakshanba
        ):
            with mock.patch('apps.support.views.timezone.localtime', return_value=moment):
                self.assertEqual(api().get('/api/v1/help/config/').json()['online'], expected, moment)

    # ── maqola bahosi ──
    def test_article_feedback(self):
        url = '/api/v1/help/feedback/'
        body = {'article': 'submitHomework', 'helpful': False, 'reason': 'different', 'comment': 'Xato 413', 'language': 'uz'}
        self.assertEqual(api().post(url, body, format='json').status_code, 401)
        self.assertEqual(api(self.user).post(url, body, format='json').status_code, 201)
        self.assertEqual(api(self.user).post(url, {**body, 'helpful': True, 'reason': 'other'}, format='json').status_code, 201)
        row = HelpArticleFeedback.objects.get()  # bitta foydalanuvchi + maqola = bitta qator, yangilandi
        self.assertEqual((row.helpful, row.reason), (True, ''))
        for bad in ({'article': ''}, {'article': 'a b'}, {'helpful': 'yes'}, {'reason': 'zzz'}, {'comment': 'x' * 501}):
            self.assertEqual(api(self.user).post(url, {**body, **bad}, format='json').status_code, 400, bad)

    # ── video ──
    def test_videos_have_description_and_category_and_filter(self):
        HelpVideo.objects.create(title='A', description="Boshlovchilar uchun", category='start', url='https://e.com/1')
        HelpVideo.objects.create(title='B', category='tech', url='https://e.com/2')
        rows = api(self.user).get('/api/v1/help/videos/').json()
        self.assertEqual({(r['title'], r['category'], r['description']) for r in rows}, {('A', 'start', 'Boshlovchilar uchun'), ('B', 'tech', '')})
        self.assertEqual([r['title'] for r in api(self.user).get('/api/v1/help/videos/?category=tech').json()], ['B'])

    # ── push ──
    def test_staff_reply_push_title_and_link(self):
        ticket = self.create().json()
        api(self.admin).post(f"/api/v1/support/tickets/{ticket['id']}/reply/", {'message': 'Parolni tiklash sahifasidan foydalaning'}, format='json')
        note = Notification.objects.get(kind='support_reply')
        data = NotificationSerializer(note).data
        self.assertEqual(data['title'], 'Murojaat #1001 ga javob keldi')
        self.assertEqual(data['body'], 'Parolni tiklash sahifasidan foydalaning')
        self.assertEqual((note.link_type, note.link_id), ('support', ticket['id']))
        from apps.notifications.services import push_title
        self.assertEqual(push_title(note), 'Murojaat #1001 ga javob keldi')

    def test_existing_tickets_get_numbers_in_creation_order(self):
        """Migratsiya mantig'i: eski qatorlar yaratilgan tartibda #1001... oladi."""
        from importlib import import_module
        from django.apps import apps

        migration = import_module('apps.support.migrations.0002_help_center_v2')
        a, b = self.create().json(), self.create().json()
        SupportTicket.objects.filter(pk=a['id']).update(number=500)
        SupportTicket.objects.filter(pk=b['id']).update(number=501)
        migration.number_existing(apps, None)
        self.assertEqual(list(SupportTicket.objects.order_by('created_at').values_list('number', flat=True)), [1001, 1002])


class StaffNotificationTests(TestCase):
    def test_superuser_without_an_admin_role_hears_about_new_tickets(self):
        """`_is_staff` superuser'ni xodim deb biladi, xabarnoma ham unga borishi kerak (rol standart "student" bo'ladi)."""
        root = User.objects.create_superuser(username='root_s', password='x')
        User.objects.filter(pk=root.pk).update(role='student')
        user = User.objects.create_user(username='asks', password='x', role='student')
        client = api(user)
        r = client.post("/api/v1/support/tickets/", {"subject": "S", "message": "M"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        kinds = NotificationRecipient.objects.filter(user=root).values_list('notification__kind', flat=True)
        self.assertEqual(list(kinds), ['support_new'])

    def test_a_ticket_closed_while_the_reply_was_being_sent_is_not_reopened(self):
        user = User.objects.create_user(username='asks2', password='x', role='student')
        ticket = SupportTicket.objects.create(user=user, subject='S', number=1)

        def closed_meanwhile(files, **kwargs):
            SupportTicket.objects.filter(pk=ticket.pk).update(status=SupportTicket.Status.CLOSED)
            return []

        with patch('apps.support.views._validate_attachments', side_effect=closed_meanwhile):
            r = api(user).post(f'/api/v1/support/tickets/{ticket.id}/reply/', {'message': 'Salom'}, format='json')
        self.assertEqual(r.status_code, 400, r.content)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, SupportTicket.Status.CLOSED)
