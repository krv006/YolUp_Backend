"""Murojaatlar real vaqtda (2026-12-05): foydalanuvchi ilovasi va admin panel bir-birini sahifani yangilamasdan ko'radi.

Hodisa `ws/notifications/` orqali (har foydalanuvchining shaxsiy guruhi) ketadi, tranzaksiya yakunlangach:
  - murojaat egasiga — `{"type": "support_ticket", "reason", "ticket"}`: `ticket` — `GET /api/v1/support/tickets/<id>/`
    javobi bilan bir xil (snake_case, xabarlari bilan);
  - support xodimlariga (admin, super admin, superuser) — `{"type": "supportTicket", "reason", "ticket"}`: `ticket` — admin
    panel (`GET /api/admin/v1/support/tickets`) elementi bilan bir xil (camelCase).
`reason`: `created` | `message` | `closed` | `rated`. Xato asosiy amalni to'xtatmaydi.
"""
import json
import logging

from asgiref.sync import async_to_sync
from django.db import transaction
from django.db.models import Q
from rest_framework.renderers import JSONRenderer

logger = logging.getLogger('apps')

REASONS = ('created', 'message', 'closed', 'rated')


def staff_ids() -> list:
    from apps.accounts.models import User

    from .views import STAFF

    return list(User.objects.filter(Q(role__in=STAFF) | Q(is_superuser=True), is_active=True).values_list('pk', flat=True))


def _json(data) -> dict:
    return json.loads(JSONRenderer().render(data))


def _send(ticket_id, reason: str) -> None:
    try:
        from channels.layers import get_channel_layer

        from apps.adminpanel.content import _get_ticket as admin_ticket, _ticket_dict as admin_ticket_dict
        from apps.notifications.realtime import group_name

        from .models import HelpConfig
        from .views import _tickets_qs, _waiting_queue, ticket_dict

        layer = get_channel_layer()
        if layer is None:
            return
        ticket = _tickets_qs().filter(pk=ticket_id).first()
        if ticket is None:
            return
        owner_view = _json(ticket_dict(ticket, viewer=ticket.user, queue=_waiting_queue(),
                                       reply_minutes=HelpConfig.get().reply_minutes, with_messages=True))
        async_to_sync(layer.group_send)(group_name(ticket.user_id), {
            'type': 'chat.signal', 'event': {'type': 'support_ticket', 'reason': reason, 'ticket': owner_view},
        })
        staff = [pk for pk in staff_ids() if pk != ticket.user_id]
        if staff:
            panel_view = _json(admin_ticket_dict(admin_ticket(ticket_id)))
            event = {'type': 'chat.signal', 'event': {'type': 'supportTicket', 'reason': reason, 'ticket': panel_view}}
            for pk in staff:
                async_to_sync(layer.group_send)(group_name(pk), event)
    except Exception:  # noqa: BLE001 — real vaqt signali murojaatni buzmasin
        logger.exception('support realtime yuborilmadi: ticket %s (%s)', ticket_id, reason)


def broadcast_ticket(ticket, reason: str) -> None:
    """Murojaat o'zgardi — egasiga va support xodimlariga (tranzaksiya yakunlangach)."""
    ticket_id = ticket.pk
    transaction.on_commit(lambda: _send(ticket_id, reason))
