"""Bildirishnoma modellari — admin bitta userga yoki hammaga xabar yuboradi.

Har yuborishda Notification (matn + nishon turi) yaratiladi, va har qabul
qiluvchi uchun alohida NotificationRecipient qatori (o'qildi/o'qilmadi holati
shu yerda, chat.RoomRead'dan farqli — bu yerda "kim aniq o'qidi" ro'yxati
kerak, shuning uchun umumiy last_read_at emas, har kishiga alohida yozuv).
"""
from django.conf import settings
from django.db.models import (
    CASCADE,
    SET_NULL,
    CharField,
    DateTimeField,
    ForeignKey,
    Index,
    JSONField,
    Q,
    TextChoices,
    TextField,
    URLField,
    UniqueConstraint,
)

from apps.core.models import TimeStampedUUIDModel


class Notification(TimeStampedUUIDModel):
    class Target(TextChoices):
        USER = 'user', 'Bitta foydalanuvchi'
        ALL = 'all', 'Hammaga'
        USERS = 'users', 'Bir nechta foydalanuvchi'  # `user_ids` ro'yxati
        PARENTS_OF = 'parents_of', "O'quvchilarning ota-onalari"  # `user_ids` — o'quvchilar
        COURSE = 'course', "Guruhning barcha o'quvchilari"  # `course_id` (+ ixtiyoriy `include_parents`)

    sender = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='sent_notifications')
    # Admin CKEditor'da yozgan matn — server tomonda tozalangan (sanitize) HTML
    description = TextField()
    target_type = CharField(max_length=12, choices=Target.choices)
    # Xabar turi — frontend matnni tahlil qilmasdan, shunga qarab alohida
    # ikonka/rang ko'rsatishi uchun (masalan "lesson_reminder",
    # "new_assignment", "deadline_halfway", "deadline_1h"). Ataylab qattiq
    # TextChoices emas — yangi turlar turli app'larda (homework, lessons,
    # admin) qo'shilaveradi, `link_type` bilan bir xil ochiq-CharField naqsh.
    # Bo'sh — oddiy admin xabari (turi yo'q).
    kind = CharField(max_length=32, blank=True)
    # Frontend bosilganda qayerga o'tishi kerakligini bildiradi (masalan
    # link_type='assignment', link_id=<uuid>) — ixtiyoriy, umumiy admin
    # xabarlarida bo'sh qoladi. AuditLog.target_type/target_id bilan bir xil
    # naqsh (CharField, FK emas — turli modellarga ishora qilishi mumkin).
    link_type = CharField(max_length=32, blank=True)
    link_id = CharField(max_length=64, blank=True)
    # Hodisaning tuzilgan ma'lumoti (masalan {student_id, device, ip, at}) — frontend matnni qayta tahlil qilmasligi uchun
    data = JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.sender.username} · {self.get_target_type_display()} · {self.created_at:%Y-%m-%d %H:%M}'


class NotificationRecipient(TimeStampedUUIDModel):
    """Yuborish paytida har qabul qiluvchi uchun bitta qator — o'qildi holati shu yerda."""

    notification = ForeignKey('notifications.Notification', CASCADE, related_name='recipients')
    user = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='received_notifications')
    read_at = DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            UniqueConstraint(fields=['notification', 'user'], name='unique_notification_recipient'),
        ]
        indexes = [  # ro'yxat (yangisi birinchi) va tez-tez so'raladigan `unread-count`
            Index(fields=['user', '-created_at'], name='notif_rcpt_user_created'),
            Index(fields=['user'], condition=Q(read_at__isnull=True), name='notif_rcpt_user_unread'),
        ]

    def __str__(self):
        state = "o'qildi" if self.read_at else "o'qilmadi"
        return f'{self.user.username} · {state}'


class PushDevice(TimeStampedUUIDModel):
    """Mobil ilova (FCM) qurilmasi — `PushSubscription` (Web Push, brauzer)
    bilan yonma-yon, alohida yo'l. `token` FCM registration token, o'zgarib
    turadi (ilova qayta o'rnatilsa, ma'lumot tozalansa va h.k.), shuning
    uchun barqaror kalit `(user, device_id)` — `token` yangilanadigan maydon.

    Bitta qurilmada hisoblar orasida almashish bor (`switch/{id}/`) — shuning
    uchun `device_id` bir xil, `user` boshqa bo'lgan bir nechta qator normal
    holat (`unique_together` aynan shuni ko'zda tutadi, `device_id`ning o'zi
    UNIQUE emas)."""

    class Platform(TextChoices):
        ANDROID = 'android', 'Android'
        IOS = 'ios', 'iOS'

    user = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='push_devices')
    device_id = CharField(max_length=128)
    token = CharField(max_length=512)
    platform = CharField(max_length=16, choices=Platform.choices)
    app_version = CharField(max_length=32, blank=True)
    # Qaysi login seansidan ro'yxatga olingan: seans yopilsa (boshqa qurilmadan chiqarish, parol tiklash) qurilma ham o'chadi
    session = ForeignKey('accounts.UserSession', SET_NULL, null=True, blank=True, related_name='push_devices')

    class Meta:
        constraints = [
            UniqueConstraint(fields=['user', 'device_id'], name='unique_push_device'),
        ]

    def __str__(self):
        return f'{self.user.username} · {self.platform} · {self.device_id[:8]}'


class PushSubscription(TimeStampedUUIDModel):
    """Brauzerning Push API orqali bergan obuna ma'lumoti — bitta foydalanuvchi
    bir nechta qurilma/brauzerdan obuna bo'lishi mumkin, har biri alohida
    qator (`endpoint` — push xizmatining o'sha aniq brauzer nusxasiga
    tegishli manzili, shuning uchun UNIQUE va amalda "qurilma ID"si vazifasini
    bajaradi)."""

    user = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='push_subscriptions')
    endpoint = URLField(max_length=500, unique=True)
    # Push API tomonidan berilgan shifrlash kalitlari — xabarni shu brauzer
    # uchun shifrlashda kerak (pywebpush kutubxonasi ishlatadi).
    p256dh = CharField(max_length=255)
    auth = CharField(max_length=255)

    def __str__(self):
        return f'{self.user.username} · {self.endpoint[:40]}...'
