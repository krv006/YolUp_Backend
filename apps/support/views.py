import json
import logging

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q
from django.http import FileResponse
from django.utils import timezone
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.parsers import JSONParser
from apps.core.limits import limited_text
from apps.core.streaming import with_range
from apps.core.text import clean_text
from apps.core.uploads import original_file_name
from apps.notifications.models import Notification
from apps.notifications.services import language_of, send_notification

from . import realtime
from .models import (
    RATING_TAGS, FaqItem, HelpArticleFeedback, HelpConfig, HelpVideo, SupportAttachment, SupportMessage, SupportTicket,
)

STAFF = (User.Role.ADMIN, User.Role.SUPER_ADMIN)
FIRST_NUMBER = 1001
DEVICE_KEYS = ('user_agent', 'language', 'platform', 'screen', 'url')
# Biriktirma: kengaytma -> (mime, faylning birinchi baytlari). Kontent haqiqatan shu turda ekanini tekshiramiz (nom yetarli emas).
ATTACHMENT_TYPES = {
    '.png': ('image/png', (b'\x89PNG\r\n\x1a\n',)),
    '.jpg': ('image/jpeg', (b'\xff\xd8\xff',)),
    '.jpeg': ('image/jpeg', (b'\xff\xd8\xff',)),
    '.pdf': ('application/pdf', (b'%PDF',)),
}


def _is_staff(user) -> bool:
    """Support xodimi: admin / super admin roli YOKI Django superuser (`createsuperuser` bilan yaratilgan hisobning roli
    standart "student" bo'ladi — 2026-12-05 gacha u murojaat va fayllarni ko'ra olmasdi)."""
    return user.role in STAFF or user.is_superuser


def _staff_users():
    """Murojaat haqida xabar oladigan xodimlar (`_is_staff` bilan bir xil qoida)."""
    return User.objects.filter(Q(role__in=STAFF) | Q(is_superuser=True), is_active=True)


def _name(user) -> str:
    return user.get_full_name() or user.username


def _waiting_queue() -> dict:
    """Hali supportdan javob olmagan ochiq murojaatlar navbati: {ticket_id: 1-o'rin, 2-o'rin ...} (eskisi oldinda)."""
    staff_reply = SupportMessage.objects.filter(ticket=OuterRef('pk'), from_staff=True)
    ids = (
        SupportTicket.objects.filter(status=SupportTicket.Status.OPEN).annotate(answered=Exists(staff_reply)).filter(answered=False)
        .order_by('created_at', 'number').values_list('id', flat=True)
    )
    return {ticket_id: position for position, ticket_id in enumerate(ids, start=1)}


def _is_unread(ticket: SupportTicket, messages: list) -> bool:
    """Supportdan egasi hali ko'rmagan javob bor (faqat murojaat egasi uchun)."""
    last_staff = max((m.created_at for m in messages if m.from_staff), default=None)
    return last_staff is not None and (ticket.user_seen_at is None or last_staff > ticket.user_seen_at)


def attachment_dict(item: SupportAttachment) -> dict:
    return {'id': str(item.id), 'name': item.name, 'size': item.size, 'mime': item.mime, 'url': f'/api/v1/support/attachments/{item.id}/'}


def ticket_dict(ticket: SupportTicket, *, viewer, queue: dict, reply_minutes: int, with_messages: bool = False) -> dict:
    """`messages` oldindan yuklangan bo'lishi kerak (`prefetch_related('messages__author', 'messages__attachments')`)."""
    messages = list(ticket.messages.all())
    last = messages[-1] if messages else None
    position = queue.get(ticket.id)
    owner = ticket.user_id == viewer.id
    data = {
        'id': str(ticket.id), 'number': ticket.number, 'category': ticket.category, 'subject': ticket.subject, 'status': ticket.status,
        'created_at': ticket.created_at, 'updated_at': ticket.updated_at, 'last_message': last.body[:120] if last else '',
        'user': {'id': str(ticket.user_id), 'name': _name(ticket.user)},
        'queue_position': position, 'queue_minutes': position * reply_minutes if position else None,
        'unread': owner and _is_unread(ticket, messages),
        'rating': {'stars': ticket.rating_stars, 'tags': ticket.rating_tags, 'comment': ticket.rating_comment} if ticket.rating_stars else None,
    }
    if with_messages:
        data['messages'] = [{
            'id': str(m.id), 'body': m.body, 'from_staff': m.from_staff, 'author': _name(m.author), 'created_at': m.created_at,
            'attachments': [attachment_dict(a) for a in m.attachments.all()],
        } for m in messages]
        if _is_staff(viewer):
            data['device_info'] = ticket.device_info
    return data


def _render(ticket: SupportTicket, viewer, **kwargs) -> dict:
    """Bitta murojaatni qaytadan (yangi xabarlar bilan) yuklab, javob shakliga keltiradi."""
    fresh = _tickets_qs().get(pk=ticket.pk)
    return ticket_dict(fresh, viewer=viewer, queue=_waiting_queue(), reply_minutes=HelpConfig.get().reply_minutes, **kwargs)


def _tickets_qs():
    return SupportTicket.objects.select_related('user').prefetch_related('messages__author', 'messages__attachments')


def _reply_title(ticket) -> str:
    """Sarlavha saqlanadi, shuning uchun murojaat egasining tilida yasaladi (javob bergan xodimning tilida emas)."""
    with translation.override(language_of(ticket.user)):
        return str(_('Murojaat #%(n)s ga javob keldi') % {'n': ticket.number})


def _notify(*, sender, recipients, text, ticket, kind, title=''):
    for user in recipients:
        try:
            send_notification(
                sender=sender, description=text, target_type=Notification.Target.USER, user_id=user.id, kind=kind,
                link_type='support', link_id=str(ticket.id), data={'title': title, 'ticket_number': ticket.number} if title else None,
            )
        except Exception:  # noqa: BLE001 — bildirishnoma murojaatni to'xtatmasin
            logging.getLogger('apps').exception('support bildirishnomasi yuborilmadi: ticket %s, user %s', ticket.id, user.id)


def _get_ticket(user, pk) -> SupportTicket:
    try:
        ticket = SupportTicket.objects.select_related('user').get(pk=pk)
    except (SupportTicket.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Murojaat topilmadi.'))
    if ticket.user_id != user.id and not _is_staff(user):
        raise PermissionDenied(_("Bu murojaatni ko'rish huquqingiz yo'q."))
    return ticket


def _clean_device_info(raw) -> dict:
    """Qurilma ma'lumoti: JSON matn yoki obyekt; faqat ma'lum kalitlar, har biri qisqartiriladi."""
    if not raw:
        return {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise ValidationError({'device_info': _("JSON bo'lishi kerak.")})
    if not isinstance(raw, dict):
        raise ValidationError({'device_info': _("Obyekt bo'lishi kerak.")})
    return {key: str(raw[key])[:300] for key in DEVICE_KEYS if raw.get(key) not in (None, '')}


# Ovozli xabar (faqat admin javobida): kengaytma -> (mime, boshlanish baytlari tekshiruvi). `ftyp` (m4a/mp4) 4-baytdan boshlanadi.
VOICE_TYPES = {
    '.webm': ('audio/webm', lambda h: h.startswith(b'\x1aE\xdf\xa3')),
    '.ogg': ('audio/ogg', lambda h: h.startswith(b'OggS')),
    '.mp3': ('audio/mpeg', lambda h: h.startswith(b'ID3') or h[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2')),
    '.m4a': ('audio/mp4', lambda h: h[4:8] == b'ftyp'),
    '.wav': ('audio/wav', lambda h: h.startswith(b'RIFF')),
}


def _validate_attachments(files, *, allow_voice: bool = False) -> list:
    """PNG/JPG/PDF (`allow_voice` bo'lsa ovozli xabar ham), hajm va soni sozlamadagi chegaradan oshmasin. Qaytaradi: [(fayl, mime)]."""
    if not files:
        return []
    config = HelpConfig.get()
    if config.attachments_max_mb <= 0:
        raise ValidationError({'attachments': [_("Fayl biriktirish hozir o'chiq.")]})
    if len(files) > config.attachments_max_files:
        raise ValidationError({'attachments': [_('Eng ko\'pi bilan %(n)s ta fayl biriktirish mumkin.') % {'n': config.attachments_max_files}]})
    result = []
    for file in files:
        suffix = '.' + file.name.rsplit('.', 1)[-1].lower() if '.' in file.name else ''
        voice = allow_voice and suffix in VOICE_TYPES
        if suffix not in ATTACHMENT_TYPES and not voice:
            raise ValidationError({'attachments': [_('Faqat PNG, JPG yoki PDF fayl mumkin.')]})
        if file.size > config.attachments_max_mb * 1024 * 1024:
            raise ValidationError({'attachments': [_('Fayl %(mb)s MB dan katta.') % {'mb': config.attachments_max_mb}]})
        head = file.read(12)
        file.seek(0)
        if voice:
            mime, matches = VOICE_TYPES[suffix]
            ok = matches(head)
        else:
            mime, signatures = ATTACHMENT_TYPES[suffix]
            ok = head.startswith(signatures)
        if not ok:
            raise ValidationError({'attachments': [_('Fayl mazmuni kengaytmasiga mos emas.')]})
        result.append((file, mime))
    return result


def _save_attachments(message: SupportMessage, validated: list) -> None:
    for file, mime in validated:
        SupportAttachment.objects.create(message=message, file=file, name=original_file_name(file.name, 'file'), size=file.size, mime=mime)


def _next_number() -> int:
    last = SupportTicket.objects.order_by('-number').values_list('number', flat=True).first()
    return (last or FIRST_NUMBER - 1) + 1


class TicketListCreateView(APIView):
    """`GET /support/tickets/` — o'zimniki (admin: `?all=1` hammasi, `?status=`);
    `POST {subject, message, category?, device_info?}` (+ `attachments` fayllar bo'lsa multipart) — yangi murojaat."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    throttle_scope = 'auth'

    def get_throttles(self):
        return super().get_throttles() if self.request.method == 'POST' else []

    def get(self, request):
        qs = _tickets_qs()
        if not (_is_staff(request.user) and request.query_params.get('all') == '1'):
            qs = qs.filter(user=request.user)
        if request.query_params.get('status'):
            qs = qs.filter(status=request.query_params['status'])
        queue, minutes = _waiting_queue(), HelpConfig.get().reply_minutes
        return Response([ticket_dict(t, viewer=request.user, queue=queue, reply_minutes=minutes) for t in qs[:100]])

    def post(self, request):
        subject = limited_text(request.data.get('subject'), 'subject', 200)
        message = limited_text(request.data.get('message'), 'message')
        category = clean_text(request.data.get('category'), 'category') or SupportTicket.Category.TECH
        if not subject:
            raise ValidationError({'subject': _('Mavzuni yozing.')})
        if not message:
            raise ValidationError({'message': _('Xabarni yozing.')})
        if category not in SupportTicket.Category.values:
            raise ValidationError({'category': _("Mavzu noto'g'ri: %(values)s") % {'values': ', '.join(SupportTicket.Category.values)}})
        device_info = _clean_device_info(request.data.get('device_info'))
        files = _validate_attachments(request.FILES.getlist('attachments'))
        ticket = self._create(request.user, subject, category, device_info, message, files)
        realtime.broadcast_ticket(ticket, 'created')
        _notify(
            sender=request.user, recipients=_staff_users(),
            text=lambda: _('Yangi murojaat #%(n)s: %(subject)s') % {'n': ticket.number, 'subject': ticket.subject}, ticket=ticket, kind='support_new',
        )
        return Response(_render(ticket, request.user, with_messages=True), status=status.HTTP_201_CREATED)

    @staticmethod
    def _create(user, subject, category, device_info, message, files) -> SupportTicket:
        for _attempt in range(5):  # bir vaqtda ikki murojaat bir xil raqam olsa (noyoblik) qayta uriniladi
            try:
                with transaction.atomic():
                    ticket = SupportTicket.objects.create(
                        user=user, subject=subject, number=_next_number(), category=category, device_info=device_info,
                        user_seen_at=timezone.now(),
                    )
                    first = SupportMessage.objects.create(ticket=ticket, author=user, body=message)
                    _save_attachments(first, files)
                return ticket
            except IntegrityError:
                continue
        raise ValidationError({'detail': _("Murojaat yaratilmadi, qayta urinib ko'ring.")})


class TicketDetailView(APIView):
    """`GET /support/tickets/<id>/` — murojaat egasi ochsa, supportning javoblari «o'qilgan» bo'ladi (`unread: false`)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        ticket = _get_ticket(request.user, pk)
        if ticket.user_id == request.user.id:
            SupportTicket.objects.filter(pk=ticket.pk).update(user_seen_at=timezone.now())
        return Response(_render(ticket, request.user, with_messages=True))


class TicketReplyView(APIView):
    """`POST {message}` (+ `attachments` fayllar bo'lsa multipart) — foydalanuvchi yoki admin javob yozadi."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def post(self, request, pk):
        ticket = _get_ticket(request.user, pk)
        body = limited_text(request.data.get('message'), 'message')
        if not body:
            raise ValidationError({'message': _('Xabarni yozing.')})
        files = _validate_attachments(request.FILES.getlist('attachments'))
        staff = _is_staff(request.user) and ticket.user_id != request.user.id  # xodimning o'z murojaati: savol, javob emas
        with transaction.atomic():
            ticket = SupportTicket.objects.select_for_update().get(pk=ticket.pk)  # fayl yuklanguncha yopilgan bo'lishi mumkin
            if ticket.status == SupportTicket.Status.CLOSED:
                raise ValidationError({'detail': _('Murojaat yopilgan.')})
            message = SupportMessage.objects.create(ticket=ticket, author=request.user, body=body, from_staff=staff)
            _save_attachments(message, files)
            ticket.status = SupportTicket.Status.ANSWERED if staff else SupportTicket.Status.OPEN
            fields = ['status', 'updated_at']
            if ticket.user_id == request.user.id:
                ticket.user_seen_at = timezone.now()
                fields.append('user_seen_at')
            ticket.save(update_fields=fields)
        if staff:
            _notify(
                sender=request.user, recipients=[ticket.user], text=body[:200], ticket=ticket, kind='support_reply',
                title=_reply_title(ticket),
            )
        else:
            _notify(sender=request.user, recipients=_staff_users(),
                    text=lambda: _('Murojaat #%(n)s ga yangi xabar: %(subject)s') % {'n': ticket.number, 'subject': ticket.subject},
                    ticket=ticket, kind='support_new')
        realtime.broadcast_ticket(ticket, 'message')
        return Response(_render(ticket, request.user, with_messages=True))


class TicketCloseView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        ticket = _get_ticket(request.user, pk)
        ticket.status = SupportTicket.Status.CLOSED
        ticket.save(update_fields=['status', 'updated_at'])
        realtime.broadcast_ticket(ticket, 'closed')
        return Response(_render(ticket, request.user))


class TicketRateView(APIView):
    """`POST /support/tickets/<id>/rate/ {stars: 1-5, tags: [...], comment}` — faqat egasi, faqat yopilgan murojaatga, bir marta."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        ticket = _get_ticket(request.user, pk)
        if ticket.user_id != request.user.id:
            raise PermissionDenied(_('Faqat murojaat egasi baholay oladi.'))
        if ticket.status != SupportTicket.Status.CLOSED:
            raise ValidationError({'detail': _('Faqat yopilgan murojaatni baholash mumkin.')})
        if ticket.rating_stars:
            raise ValidationError({'detail': _('Murojaat allaqachon baholangan.')})
        stars = request.data.get('stars')
        if isinstance(stars, bool) or not isinstance(stars, int) or not 1 <= stars <= 5:
            raise ValidationError({'stars': _("1 dan 5 gacha butun son bo'lishi kerak.")})
        tags = request.data.get('tags') or []
        if not isinstance(tags, list) or any(tag not in RATING_TAGS for tag in tags):
            raise ValidationError({'tags': _("Ruxsat etilgan qiymatlar: %(values)s") % {'values': ', '.join(RATING_TAGS)}})
        comment = clean_text(request.data.get('comment'), 'comment')
        if len(comment) > 500:
            raise ValidationError({'comment': _('500 belgidan oshmasin.')})
        ticket.rating_stars, ticket.rating_tags, ticket.rating_comment = stars, list(dict.fromkeys(tags)), comment
        ticket.save(update_fields=['rating_stars', 'rating_tags', 'rating_comment', 'updated_at'])
        realtime.broadcast_ticket(ticket, 'rated')
        return Response(_render(ticket, request.user))


class AttachmentView(APIView):
    """`GET /support/attachments/<id>/` — biriktirilgan faylni murojaat egasi va support (admin) ko'radi."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            item = SupportAttachment.objects.select_related('message__ticket').get(pk=pk)
        except (SupportAttachment.DoesNotExist, ValueError, TypeError):
            raise NotFound(_('Fayl topilmadi.'))
        _get_ticket(request.user, item.message.ticket_id)  # ruxsatni tekshiradi
        try:
            handle = item.file.open('rb')
        except FileNotFoundError:
            raise NotFound(_('Fayl topilmadi.'))
        response = FileResponse(handle, content_type=item.mime, filename=item.name)
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'
        return with_range(request, response)


def _is_open_now(config: HelpConfig) -> bool:
    if config.online_mode == HelpConfig.OnlineMode.ON:
        return True
    if config.online_mode == HelpConfig.OnlineMode.OFF:
        return False
    now = timezone.localtime()
    days = {int(d) for d in config.work_days.split(',') if d.strip().isdigit()}
    return now.weekday() in days and config.work_start <= now.time().replace(tzinfo=None) < config.work_end


class HelpConfigView(APIView):
    """`GET /help/config/` — kontaktlar, ish vaqti, `online`, fayl chegarasi. Tokensiz ham ochiladi."""

    permission_classes = [AllowAny]

    def get(self, request):
        config = HelpConfig.get()
        return Response({
            'online': _is_open_now(config), 'reply_minutes': config.reply_minutes, 'hours': config.hours,
            'telegram': config.telegram, 'telegram_url': config.telegram_url, 'phone': config.phone,
            'attachments': {'max_mb': config.attachments_max_mb, 'max_files': config.attachments_max_files},
        })


class HelpVideoListView(APIView):
    """`GET /help/videos/?role=teacher|student|parent&category=` — sarlavha, tavsif, kategoriya, davomiylik, URL (admin panelda boshqariladi)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        role = request.query_params.get('role') or request.user.role
        qs = HelpVideo.objects.filter(is_active=True).filter(Q(role='') | Q(role=role))
        if request.query_params.get('category'):
            qs = qs.filter(category=request.query_params['category'])
        return Response([{
            'id': str(v.id), 'title': v.title, 'description': v.description, 'category': v.category, 'url': v.url,
            'duration_seconds': v.duration_seconds,
        } for v in qs])


class FaqListView(APIView):
    """`GET /help/faq/?role=` — savol-javoblar."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        role = request.query_params.get('role') or request.user.role
        qs = FaqItem.objects.filter(is_active=True).filter(Q(role='') | Q(role=role))
        return Response([{'id': str(f.id), 'question': f.question, 'answer': f.answer} for f in qs])


class ArticleFeedbackView(APIView):
    """`POST /help/feedback/ {article, helpful, reason?, comment?, language?}` -> 201. Bir foydalanuvchi bitta maqolaga bitta javob
    (qayta yuborsa yangilanadi)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        article = clean_text(request.data.get('article'), 'article')
        helpful = request.data.get('helpful')
        reason = clean_text(request.data.get('reason'), 'reason')
        comment = clean_text(request.data.get('comment'), 'comment')
        if not article or len(article) > 64 or not all(c.isalnum() or c in '_-' for c in article):
            raise ValidationError({'article': _("Maqola kaliti noto'g'ri.")})
        if not isinstance(helpful, bool):
            raise ValidationError({'helpful': _("true yoki false bo'lishi kerak.")})
        if reason and reason not in HelpArticleFeedback.Reason.values:
            raise ValidationError({'reason': _("Ruxsat etilgan qiymatlar: %(values)s") % {'values': ', '.join(HelpArticleFeedback.Reason.values)}})
        if len(comment) > 500:
            raise ValidationError({'comment': _('500 belgidan oshmasin.')})
        HelpArticleFeedback.objects.update_or_create(
            user=request.user, article=article,
            defaults={'helpful': helpful, 'reason': '' if helpful else reason, 'comment': comment, 'language': clean_text(request.data.get('language'), 'language')[:5]},
        )
        return Response(status=status.HTTP_201_CREATED)
