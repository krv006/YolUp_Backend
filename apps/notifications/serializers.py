from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.accounts.serializers import ContactUserSerializer, UserSerializer

from .models import Notification, NotificationRecipient, PushDevice
from .push_safety import is_public_endpoint


CATEGORIES = (
    'assignment', 'submission', 'lesson_reminder', 'member_joined', 'mention', 'payment', 'announcement',
)


def category_of(kind: str, link_type: str = '') -> str:
    """Frontend ikonka tanlashi uchun barqaror tur: `kind` ichki va ko'p (yangilari qo'shilaveradi),
    `category` esa doim yuqoridagi 7 tadan biri."""
    kind = kind or ''
    if kind in CATEGORIES:
        return kind
    if kind == 'new_quiz':
        return 'assignment'
    if kind == 'homework_submitted':
        return 'submission'  # link_type=assignment bo'lsa ham: bu o'qituvchiga "topshirdi" xabari
    if kind in ('enrollment.requested', 'voice.join_requested'):
        return 'member_joined'
    if kind.startswith(('new_assignment', 'deadline')) or link_type == 'assignment':
        return 'assignment'
    if kind.startswith('homework_') or link_type == 'submission':
        return 'submission'
    if kind.startswith('payment'):
        return 'payment'
    if kind in ('lesson.finished', 'lesson.scheduled', 'lesson.scheduled_today', 'lesson.started', 'lesson.rescheduled', 'lesson.ending_soon'):
        return 'lesson_reminder'
    return 'announcement'


CATEGORY_TITLES = {
    'assignment': 'Yangi vazifa', 'submission': 'Vazifa natijasi', 'lesson_reminder': 'Dars eslatmasi',
    'member_joined': "Qo'shilish so'rovi", 'mention': 'Sizni eslatishdi', 'payment': "To'lov", 'announcement': "E'lon",
}
KIND_TITLES = {
    'homework_pending_review': 'Tekshiruv kutmoqda', 'new_assignment': 'Yangi vazifa', 'new_quiz': 'Yangi test',
    'link.approved': "Bog'lanish tasdiqlandi", 'enrollment.removed': 'Guruhdan chiqarildingiz', 'course_deleted': 'Guruh yopildi', 'homework_submitted': 'Vazifa topshirildi',
    'enrollment.requested': "Qo'shilish so'rovi", 'lesson.scheduled': 'Yangi dars', 'homework_reviewed': 'Yangi baho',
    'homework_resubmit': 'Qayta topshirish', 'homework_reminder': 'Vazifa eslatmasi',
    'ai_quiz_ready': 'AI test tayyor', 'ai_quiz_failed': 'AI test yaratilmadi',
    'lesson_cancelled': 'Dars bekor qilindi', 'lesson.finished': 'Dars tugadi', 'lesson_invite': 'Darsga taklif', 'exam_scheduled': 'Imtihon belgilandi',
    'exam_rescheduled': "Imtihon vaqti o'zgardi", 'exam_cancelled': 'Imtihon bekor qilindi',
    'teacher_approved': 'Hisob tasdiqlandi', 'teacher_pending_approval': 'Tasdiq kutilmoqda',
    'chat_message': 'Yangi xabar',
    'certificate_verified': 'Sertifikat tasdiqlandi', 'certificate_rejected': 'Sertifikat rad etildi',
    'certificate_pending': 'Sertifikat tekshiruvi', 'recording_ready': 'Dars yozuvi tayyor', 'disk_alert': 'Disk to\'lmoqda', 'cpu_steal_alert': 'CPU sekinlashishi',
    'recording_failed': 'Yozuv birlashtirilmadi',
    'security.new_device': 'Yangi qurilmadan kirish', 'attendance.joined': 'Darsga kirdi', 'attendance.late': 'Darsga kechikdi',
    'attendance.missed': 'Darsga kelmadi', 'focus.alert': 'Darsdan chiqib ketdi', 'link.revoked': "Bog'lanish uzildi", 'consent.changed': "Rozilik o'zgardi",
    'security.session_ended': 'Seans tugatildi', 'homework_due_soon': 'Vazifa muddati yaqin', 'link.request': "Bog'lanish so'rovi", 'link.remind': "Bog'lanish eslatmasi",
    'enrollment.approved': 'Guruhga qabul', 'enrollment.declined': "Qo'shilish so'rovi rad etildi", 'enrollment.invited': 'Guruhga taklif',
    'enrollment.invitation_accepted': 'Taklif qabul qilindi', 'enrollment.invitation_declined': 'Taklif rad etildi',
    'member_joined': "Qo'shilish so'rovi", 'club_added': "Klubga qo'shildingiz", 'lesson.started': 'Dars boshlandi', 'lesson.rescheduled': "Dars vaqti o'zgardi", 'lesson.ending_soon': 'Dars tugayapti',
    'lesson.scheduled_today': 'Bugungi dars', 'lesson_reminder': 'Dars eslatmasi', 'exam_reminder': 'Imtihon eslatmasi',
    'payment_reminder': "To'lov eslatmasi", 'quiz_result': 'Test natijasi', 'mention': 'Sizni eslatishdi',
    'chat.direct_request': "Yozish so'rovi", 'chat.direct_open': 'Yangi suhbat', 'chat.direct_accept': "Yozish so'rovi qabul qilindi",
    'spam_report': 'Shikoyat', 'support_new': 'Yangi murojaat', 'support_reply': 'Murojaatga javob', 'push_test': 'Sinov xabari',
    'system': 'Tizim xabari',
    'voice.opened': 'Ovozli suhbat boshlandi', 'voice.scheduled': 'Ovozli suhbat belgilandi', 'voice.invited': 'Ovozli suhbatga taklif',
    'voice.join_requested': "Kirish so'rovi", 'voice.request_approved': "Kirish so'rovi qabul qilindi",
    'voice.request_denied': "Kirish so'rovi rad etildi",
}


def title_of(kind: str, link_type: str = '') -> str:
    """Qisqa sarlavha (ro'yxat kartasi uchun): `kind` bo'yicha, bo'lmasa `category` bo'yicha."""
    return KIND_TITLES.get(kind or '') or CATEGORY_TITLES[category_of(kind, link_type)]


class NotificationSerializer(serializers.ModelSerializer):
    """Xabarning o'zi — sender + matn (inbox va WS push uchun ham ishlatiladi). `title` — qisqa sarlavha,
    `body` — HTML'siz oddiy matn; `description` (HTML) eskicha qoladi."""

    sender = UserSerializer(read_only=True)
    category = serializers.SerializerMethodField()
    title = serializers.SerializerMethodField()
    body = serializers.SerializerMethodField()
    link = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            'id', 'sender', 'description', 'title', 'body', 'target_type', 'kind', 'category', 'link_type', 'link_id',
            'link', 'data', 'created_at',
        ]

    def get_link(self, obj) -> dict | None:
        """`link_type`/`link_id` ning tuzilgan ko'rinishi: `{kind, id}` (yo'q bo'lsa `null`)."""
        return {'kind': obj.link_type, 'id': obj.link_id} if obj.link_type else None

    def get_category(self, obj) -> str:
        return category_of(obj.kind, obj.link_type)

    def get_title(self, obj) -> str:
        from .services import announce_title

        return announce_title(obj) or title_of(obj.kind, obj.link_type)

    def get_body(self, obj) -> str:
        from .services import strip_html

        return strip_html(obj.description or '')


class InboxItemSerializer(serializers.ModelSerializer):
    """Foydalanuvchining inbox qatori — NotificationRecipient asosida."""

    notification = NotificationSerializer(read_only=True)
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = NotificationRecipient
        fields = ['id', 'notification', 'is_read', 'read_at', 'created_at']

    def get_is_read(self, obj) -> bool:
        return obj.read_at is not None


class RecipientStatusSerializer(serializers.ModelSerializer):
    """Admin uchun: aynan kim o'qidi, kim o'qimadi."""

    user = ContactUserSerializer(read_only=True)

    class Meta:
        model = NotificationRecipient
        fields = ['user', 'read_at']


class SentNotificationSerializer(serializers.ModelSerializer):
    """Admin yuborganlar ro'yxati — o'qildi/jami soni bilan."""

    read_count = serializers.SerializerMethodField()
    total_count = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ['id', 'description', 'target_type', 'created_at', 'read_count', 'total_count']

    def get_read_count(self, obj) -> int:
        return sum(1 for r in obj.recipients.all() if r.read_at is not None)

    def get_total_count(self, obj) -> int:
        return len(obj.recipients.all())


class SendNotificationSerializer(serializers.Serializer):
    description = serializers.CharField()
    target_type = serializers.ChoiceField(choices=Notification.Target.choices)
    user_id = serializers.UUIDField(required=False, allow_null=True)
    # `users` / `parents_of` uchun: bitta so'rovda ko'pchilikka (ko'pi bilan 500)
    user_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=False, max_length=500)
    # `course` uchun: shu guruhning barcha tasdiqlangan o'quvchilari; `include_parents` — ularning ota-onalariga ham
    course_id = serializers.UUIDField(required=False, allow_null=True)
    include_parents = serializers.BooleanField(required=False, default=False)
    kind = serializers.CharField(required=False, allow_blank=True, max_length=32, default='')
    link_type = serializers.CharField(required=False, allow_blank=True, max_length=32, default='')
    link_id = serializers.CharField(required=False, allow_blank=True, max_length=64, default='')


class PushSubscribeSerializer(serializers.Serializer):
    """Brauzerning `PushSubscription.toJSON()` shakli."""

    endpoint = serializers.URLField(max_length=500)
    keys = serializers.DictField(child=serializers.CharField())

    def validate_endpoint(self, value):
        if not is_public_endpoint(value):  # server shu manzilga o'zi so'rov yuboradi
            raise serializers.ValidationError(_("Push manzili noto'g'ri."))
        return value

    def validate_keys(self, value):
        missing = {'p256dh', 'auth'} - set(value)
        if missing:
            raise serializers.ValidationError(f"Kalitlar yetishmayapti: {sorted(missing)}")
        return value


class PushUnsubscribeSerializer(serializers.Serializer):
    endpoint = serializers.URLField(max_length=500)


class PushDeviceSerializer(serializers.Serializer):
    """Mobil (FCM) qurilmani ro'yxatga olish — PUSH-BACKEND.md 2.1."""

    token = serializers.CharField(max_length=512)
    platform = serializers.ChoiceField(choices=PushDevice.Platform.choices)
    device_id = serializers.CharField(max_length=128)
    app_version = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')


class PushDeviceRemoveSerializer(serializers.Serializer):
    device_id = serializers.CharField(max_length=128)
