"""Bildirishnoma views — yupqa qatlam: HTTP <-> service/selector."""
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import RequirePerm, user_has_perm

from . import selectors, services
from .models import Notification
from .serializers import (
    InboxItemSerializer,
    NotificationSerializer,
    PushDeviceRemoveSerializer,
    PushDeviceSerializer,
    PushSubscribeSerializer,
    PushUnsubscribeSerializer,
    RecipientStatusSerializer,
    SendNotificationSerializer,
    SentNotificationSerializer,
)


class CanSendNotifications(IsAuthenticated):
    """`notification.send` (admin) yoki `notification.send_students` (o'qituvchi — faqat o'z o'quvchilariga)."""

    def has_permission(self, request, view):
        return bool(
            super().has_permission(request, view)
            and (user_has_perm(request.user, 'notification.send') or user_has_perm(request.user, 'notification.send_students'))
        )


class NotificationViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """GET /notifications/ — mening inbox'im. Admin uchun qo'shimcha action'lar."""

    def get_permissions(self):
        if self.action == 'send':
            return [CanSendNotifications()]  # admin (hamma) yoki o'qituvchi (faqat o'z o'quvchilari)
        if self.action in ('sent', 'recipients'):
            return [RequirePerm('notification.send')()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == 'send':
            return SendNotificationSerializer
        if self.action == 'sent':
            return SentNotificationSerializer
        if self.action == 'recipients':
            return RecipientStatusSerializer
        return InboxItemSerializer

    def get_queryset(self):
        if self.action == 'sent':
            return selectors.sent_by(self.request.user)
        return selectors.inbox_for(self.request.user)

    @action(detail=False, methods=['post'])
    def send(self, request):
        """Admin: bitta userga (`target_type=user` + `user_id`) yoki hammaga (`target_type=all`)."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not user_has_perm(request.user, 'notification.send'):
            services.authorize_teacher_targets(
                teacher=request.user, target_type=data['target_type'], user_ids=data.get('user_ids'),
                course_id=data.get('course_id'),
            )
            # O'qituvchi tizim havolalarini (link_*) yasay olmaydi; `kind` faqat eslatma turlari bilan cheklangan
            data = {**data, 'link_type': '', 'link_id': ''}
            if data.get('kind') not in ('homework_reminder', 'lesson_reminder'):
                data['kind'] = ''
        notification = services.send_notification(sender=request.user, request=request, **data)
        return Response(NotificationSerializer(notification).data, status=status.HTTP_201_CREATED)

    @action(detail=False)
    def sent(self, request):
        """Admin: o'zi yuborganlari — har birida o'qildi/jami soni."""
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @action(detail=True)
    def recipients(self, request, pk=None):
        """Admin: aniq shu xabarni kim o'qidi, kim o'qimadi."""
        notification = get_object_or_404(Notification, pk=pk, sender=request.user)
        qs = notification.recipients.select_related('user').order_by('user__first_name')
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=True, methods=['post'])
    def read(self, request, pk=None):
        services.mark_read(user=request.user, notification_id=pk)
        return Response({'ok': True})

    @action(detail=False, methods=['post'], url_path='mark-unread')
    def mark_unread(self, request):
        """`{ids: [...]}` — shu bildirishnomalarni qayta o'qilmagan qiladi ("Bekor qilish" uchun)."""
        ids = request.data.get('ids')
        if not isinstance(ids, list) or not ids or len(ids) > 500:
            raise ValidationError({'ids': _("1 tadan 500 tagacha bildirishnoma id'si ro'yxati kerak.")})
        return Response({'updated': services.mark_unread(user=request.user, ids=ids)})

    def destroy(self, request, pk=None):
        """DELETE /notifications/<id>/ — faqat o'zining inbox'idan o'chiradi."""
        services.delete_for_user(user=request.user, notification_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['post'], url_path='read-all')
    def read_all(self, request):
        """Hamma o'qilmagan bildirishnomani bitta so'rovda o'qilgan deb belgilaydi."""
        return Response({'updated': services.mark_all_read(user=request.user)})

    @action(detail=False, url_path='unread-count')
    def unread_count(self, request):
        return Response({'count': selectors.unread_count(request.user)})

    @action(detail=False, url_path='push/vapid-key')
    def vapid_key(self, request):
        """Frontend `PushManager.subscribe()` chaqirishdan oldin shu ochiq
        kalitni so'raydi (`applicationServerKey`)."""
        return Response({'public_key': settings.VAPID_PUBLIC_KEY})

    @action(detail=False, methods=['post'], url_path='push/subscribe')
    def push_subscribe(self, request):
        """Brauzer `subscription.toJSON()` natijasini shu yerga yuboradi —
        {"endpoint": "...", "keys": {"p256dh": "...", "auth": "..."}}."""
        serializer = PushSubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.save_push_subscription(
            user=request.user,
            endpoint=serializer.validated_data['endpoint'],
            p256dh=serializer.validated_data['keys']['p256dh'],
            auth=serializer.validated_data['keys']['auth'],
        )
        return Response({'ok': True}, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'], url_path='push/unsubscribe')
    def push_unsubscribe(self, request):
        serializer = PushUnsubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        removed = services.remove_push_subscription(
            user=request.user, endpoint=serializer.validated_data['endpoint'],
        )
        return Response({'removed': removed})

    @action(detail=False, methods=['post', 'delete'], url_path='push/device')
    def push_device(self, request):
        """Mobil (FCM) qurilma — PUSH-BACKEND.md 2.1/2.2.
        POST: ro'yxatga olish/yangilash (har ilova ochilganda chaqiriladi).
        DELETE: chiqishda (yoki eskirgan qurilmani) o'chirish."""
        if request.method == 'DELETE':
            serializer = PushDeviceRemoveSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            removed = services.remove_push_device(
                user=request.user, device_id=serializer.validated_data['device_id'],
            )
            return Response({'removed': removed})

        serializer = PushDeviceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.register_push_device(
            user=request.user, session_id=(request.auth or {}).get('sid'), **serializer.validated_data,
        )
        return Response({'ok': True}, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'], url_path='push/test')
    def push_test(self, request):
        """O'ziga sinov bildirishnomasi — token -> baza -> FCM -> telefon
        zanjirini bitta tugma bilan tekshirish uchun (PUSH-BACKEND.md 2.3)."""
        notification = services.send_notification(
            sender=request.user, description='Bu — sinov bildirishnomasi.',
            target_type=Notification.Target.USER, user_id=request.user.id,
            kind='push_test', request=request,
        )
        return Response(NotificationSerializer(notification).data, status=status.HTTP_201_CREATED)
