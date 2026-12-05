"""Murojaatlar real vaqtda (2026-12-05): foydalanuvchi ilovasi <-> admin panel, `ws/notifications/` orqali."""
from django.test import TransactionTestCase


class SupportRealtimeTests(TransactionTestCase):
    async def test_user_app_and_admin_panel_see_each_other_live(self):
        from channels.db import database_sync_to_async
        from channels.testing import WebsocketCommunicator
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import AccessToken

        from apps.accounts.models import User
        from root.asgi import application

        def make():
            user = User.objects.create(username='sr_u', role=User.Role.TEACHER, is_approved=True)
            admin = User.objects.create(username='sr_a', role=User.Role.SUPER_ADMIN)
            root = User.objects.create_superuser(username='sr_root', password='x')  # roli "student", lekin xodim
            outsider = User.objects.create(username='sr_o', role=User.Role.STUDENT)
            return user, admin, root, outsider

        user, admin, root, outsider = await database_sync_to_async(make)()

        async def connect(who):
            ws = WebsocketCommunicator(application, f'/ws/notifications/?token={AccessToken.for_user(who)}')
            self.assertTrue((await ws.connect())[0])
            return ws

        async def next_of(ws, kind, reason=None):
            for _ in range(15):
                event = await ws.receive_json_from(timeout=3)
                if event.get('type') == kind and reason in (None, event.get('reason')):
                    return event
            self.fail(f'{kind} kelmadi')

        def call(who, method, url, data=None):
            client = APIClient()
            client.force_authenticate(who)
            return getattr(client, method)(url, data or {}, format='json')

        app, panel, root_ws, other = await connect(user), await connect(admin), await connect(root), await connect(outsider)

        # 1) foydalanuvchi murojaat ochdi -> admin panel ro'yxatiga darhol tushadi
        created = await database_sync_to_async(call)(user, 'post', '/api/v1/support/tickets/', {'subject': 'Test', 'message': 'Salom'})
        self.assertEqual(created.status_code, 201)
        ticket_id = created.json()['id']
        event = await next_of(panel, 'supportTicket')
        self.assertEqual((event['reason'], event['ticket']['id'], event['ticket']['status']), ('created', ticket_id, 'open'))
        self.assertEqual(event['ticket']['messages'][0]['text'], 'Salom')  # panel shakli: camelCase
        self.assertEqual((await next_of(root_ws, 'supportTicket'))['reason'], 'created')
        own = await next_of(app, 'support_ticket')
        self.assertEqual((own['reason'], own['ticket']['id']), ('created', ticket_id))

        # 2) admin paneldan javob -> foydalanuvchi suhbatiga darhol, holat "answered"
        reply = await database_sync_to_async(call)(admin, 'post', f'/api/admin/v1/support/tickets/{ticket_id}/replies', {'text': 'uxla'})
        self.assertEqual(reply.status_code, 200, reply.content)
        event = await next_of(app, 'support_ticket')
        self.assertEqual((event['reason'], event['ticket']['status']), ('message', 'answered'))
        self.assertIn('uxla', [m['body'] for m in event['ticket']['messages']])
        self.assertEqual((await next_of(panel, 'supportTicket'))['reason'], 'message')  # boshqa admin oynalari ham

        # 3) foydalanuvchi yozdi -> panelda darhol
        await database_sync_to_async(call)(user, 'post', f'/api/v1/support/tickets/{ticket_id}/reply/', {'message': 'aldaman'})
        event = await next_of(panel, 'supportTicket')
        self.assertEqual((event['reason'], event['ticket']['messages'][-1]['text'], event['ticket']['status']), ('message', 'aldaman', 'open'))

        # 4) admin yopdi -> foydalanuvchida "yopilgan"
        await database_sync_to_async(call)(admin, 'post', f'/api/admin/v1/support/tickets/{ticket_id}/close')
        event = await next_of(app, 'support_ticket', 'closed')
        self.assertEqual(event['ticket']['status'], 'closed')

        # begona foydalanuvchiga hech narsa bormaydi
        self.assertTrue(await other.receive_nothing(timeout=0.3))
        for ws in (app, panel, root_ws, other):
            await ws.disconnect()
