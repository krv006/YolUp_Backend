from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.core.limits import check_ahead

from .models import VoiceRoom, VoiceRoomJoinRequest


class VoiceRoomCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = VoiceRoom
        fields = ['course', 'title', 'access_mode', 'speak_mode', 'scheduled_at']

    def validate_scheduled_at(self, value):
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError(_("Boshlanish vaqti kelajakda bo'lishi kerak."))
        return check_ahead(value, 'scheduled_at')


class VoiceRoomSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    participant_count = serializers.SerializerMethodField()
    # Xona egasi: `host_id` — foydalanuvchi id'si; `host_identity` — LiveKit'dagi ishtirokchi `identity`si (`user-<id>`),
    # shu bilan `participant.identity` ni to'g'ridan-to'g'ri solishtirish mumkin ("Xona egasi" belgisi uchun)
    host_id = serializers.SerializerMethodField()
    host_identity = serializers.SerializerMethodField()
    host_name = serializers.SerializerMethodField()
    # So'rov yuborgan foydalanuvchi uchun: o'z so'rovi/taklifi holati va xonaga hozir kira oladimi (`invite_only` tugmasi)
    my_request_status = serializers.SerializerMethodField()
    can_join = serializers.SerializerMethodField()

    class Meta:
        model = VoiceRoom
        fields = [
            'id', 'course', 'created_by', 'created_by_name', 'title', 'access_mode', 'speak_mode', 'status',
            'scheduled_at', 'started_at', 'ended_at', 'participant_count', 'created_at', 'host_id', 'host_identity',
            'host_name', 'my_request_status', 'can_join',
        ]

    def get_host_id(self, obj) -> str:
        return str(obj.created_by_id)

    def get_host_identity(self, obj) -> str:
        return f'user-{obj.created_by_id}'

    def get_host_name(self, obj) -> str:
        return obj.created_by.get_full_name() or obj.created_by.username

    def _viewer(self):
        user = getattr(self.context.get('request'), 'user', None)
        return user if user is not None and user.is_authenticated else None

    def get_my_request_status(self, obj) -> str | None:
        viewer = self._viewer()
        if viewer is None or obj.access_mode != VoiceRoom.AccessMode.INVITE_ONLY:
            return None
        return obj.join_requests.filter(user=viewer).values_list('status', flat=True).first()

    def get_can_join(self, obj) -> bool:
        viewer = self._viewer()
        if viewer is None or obj.status == VoiceRoom.Status.ENDED:
            return False
        if viewer.id in (obj.created_by_id, obj.course.teacher_id):
            return True
        if obj.status == VoiceRoom.Status.SCHEDULED and obj.scheduled_at and obj.scheduled_at > timezone.now():
            return False
        return obj.access_mode == VoiceRoom.AccessMode.OPEN or self.get_my_request_status(obj) == VoiceRoomJoinRequest.Status.APPROVED

    def get_participant_count(self, obj) -> int:
        return obj.participants.filter(left_at__isnull=True).count()


class VoiceRoomJoinRequestSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source='user.username', read_only=True)
    name = serializers.SerializerMethodField()
    avatar = serializers.ImageField(source='user.avatar', read_only=True, use_url=True)

    class Meta:
        model = VoiceRoomJoinRequest
        fields = ['id', 'room', 'user', 'user_name', 'name', 'avatar', 'status', 'created_at']

    def get_name(self, obj) -> str:
        return obj.user.get_full_name() or obj.user.username
