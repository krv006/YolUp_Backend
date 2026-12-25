from django.utils.translation import get_language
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
    'assignment': _('Yangi vazifa'), 'submission': _('Vazifa natijasi'), 'lesson_reminder': _('Dars eslatmasi'),
    'member_joined': _("Qo'shilish so'rovi"), 'mention': _('Sizni eslatishdi'), 'payment': _("To'lov"), 'announcement': _("E'lon"),
}
KIND_TITLES = {
    'homework_pending_review': _('Tekshiruv kutmoqda'), 'new_assignment': _('Yangi vazifa'), 'new_quiz': _('Yangi test'),
    'link.approved': _("Bog'lanish tasdiqlandi"), 'enrollment.removed': _('Guruhdan chiqarildingiz'), 'course_deleted': _('Guruh yopildi'), 'homework_submitted': _('Vazifa topshirildi'),
    'enrollment.requested': _("Qo'shilish so'rovi"), 'lesson.scheduled': _('Yangi dars'), 'homework_reviewed': _('Yangi baho'),
    'homework_resubmit': _('Qayta topshirish'), 'homework_reminder': _('Vazifa eslatmasi'),
    'ai_quiz_ready': _('AI test tayyor'), 'ai_quiz_failed': _('AI test yaratilmadi'),
    'lesson_cancelled': _('Dars bekor qilindi'), 'lesson.finished': _('Dars tugadi'), 'lesson_invite': _('Darsga taklif'), 'exam_scheduled': _('Imtihon belgilandi'),
    'exam_rescheduled': _("Imtihon vaqti o'zgardi"), 'exam_cancelled': _('Imtihon bekor qilindi'),
    'teacher_approved': _('Hisob tasdiqlandi'), 'teacher_pending_approval': _('Tasdiq kutilmoqda'),
    'chat_message': _('Yangi xabar'),
    'certificate_verified': _('Sertifikat tasdiqlandi'), 'certificate_rejected': _('Sertifikat rad etildi'),
    'certificate_pending': _('Sertifikat tekshiruvi'), 'recording_ready': _('Dars yozuvi tayyor'), 'disk_alert': _('Disk to\'lmoqda'), 'cpu_steal_alert': _('CPU sekinlashishi'),
    'recording_failed': _('Yozuv birlashtirilmadi'),
    'security.new_device': _('Yangi qurilmadan kirish'), 'attendance.joined': _('Darsga kirdi'), 'attendance.late': _('Darsga kechikdi'),
    'attendance.missed': _('Darsga kelmadi'), 'focus.alert': _('Darsdan chiqib ketdi'), 'link.revoked': _("Bog'lanish uzildi"), 'consent.changed': _("Rozilik o'zgardi"),
    'security.session_ended': _('Seans tugatildi'), 'homework_due_soon': _('Vazifa muddati yaqin'), 'link.request': _("Bog'lanish so'rovi"), 'link.remind': _("Bog'lanish eslatmasi"),
    'enrollment.approved': _('Guruhga qabul'), 'enrollment.declined': _("Qo'shilish so'rovi rad etildi"), 'enrollment.invited': _('Guruhga taklif'),
    'enrollment.invitation_accepted': _('Taklif qabul qilindi'), 'enrollment.invitation_declined': _('Taklif rad etildi'),
    'member_joined': _("Qo'shilish so'rovi"), 'club_added': _("Klubga qo'shildingiz"), 'lesson.started': _('Dars boshlandi'), 'lesson.rescheduled': _("Dars vaqti o'zgardi"), 'lesson.ending_soon': _('Dars tugayapti'),
    'lesson.scheduled_today': _('Bugungi dars'), 'lesson_reminder': _('Dars eslatmasi'), 'exam_reminder': _('Imtihon eslatmasi'),
    'payment_reminder': _("To'lov eslatmasi"), 'quiz_result': _('Test natijasi'), 'mention': _('Sizni eslatishdi'),
    'chat.direct_request': _("Yozish so'rovi"), 'chat.direct_open': _('Yangi suhbat'), 'chat.direct_accept': _("Yozish so'rovi qabul qilindi"),
    'spam_report': _('Shikoyat'), 'support_new': _('Yangi murojaat'), 'support_reply': _('Murojaatga javob'), 'push_test': _('Sinov xabari'),
    'system': _('Tizim xabari'),
    'voice.opened': _('Ovozli suhbat boshlandi'), 'voice.scheduled': _('Ovozli suhbat belgilandi'), 'voice.invited': _('Ovozli suhbatga taklif'),
    'voice.join_requested': _("Kirish so'rovi"), 'voice.request_approved': _("Kirish so'rovi qabul qilindi"),
    'voice.request_denied': _("Kirish so'rovi rad etildi"),
}


def title_of(kind: str, link_type: str = '') -> str:
    """Qisqa sarlavha (ro'yxat kartasi uchun): `kind` bo'yicha, bo'lmasa `category` bo'yicha."""
    return str(KIND_TITLES.get(kind or '') or CATEGORY_TITLES[category_of(kind, link_type)])


class NotificationSerializer(serializers.ModelSerializer):
    """Xabarning o'zi — sender + matn (inbox va WS push uchun ham ishlatiladi). `title` — qisqa sarlavha,
    `body` — HTML'siz oddiy matn; `description` (HTML) eskicha qoladi."""

    sender = UserSerializer(read_only=True)
    category = serializers.SerializerMethodField()
    title = serializers.SerializerMethodField()
    body = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    data = serializers.SerializerMethodField()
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

        return strip_html(self.get_description(obj))

    def get_description(self, obj) -> str:
        from .services import text_for

        return text_for(obj, (get_language() or 'uz').split('-')[0]) or ''

    def get_data(self, obj) -> dict:
        return {key: value for key, value in (obj.data or {}).items() if key != 'i18n'}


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
