"""Yordam markazi: murojaatlar (qo'llab-quvvatlash), video qo'llanmalar va tez-tez beriladigan savollar (admin boshqaradi)."""
import uuid
from pathlib import Path

from django.conf import settings
from django.db.models import (
    CASCADE, BooleanField, CharField, DateTimeField, FileField, ForeignKey, JSONField, PositiveIntegerField, PositiveSmallIntegerField,
    TextChoices, TextField, TimeField, URLField, UniqueConstraint,
)

from apps.core.models import TimeStampedUUIDModel

RATING_TAGS = ('fast', 'clear', 'polite', 'solved')


def support_file_path(instance, filename: str) -> str:
    """Yopiq papka (`/media/support_files/` Caddy'da ochiq berilmaydi); asl nom saqlanmaydi (`name` maydonida)."""
    return f'support_files/{uuid.uuid4().hex}{Path(filename or "").suffix.lower()[:10]}'


class SupportTicket(TimeStampedUUIDModel):
    class Status(TextChoices):
        OPEN = 'open', 'Ochiq'
        ANSWERED = 'answered', 'Javob berildi'
        CLOSED = 'closed', 'Yopilgan'

    class Category(TextChoices):
        TECH = 'tech', 'Texnik muammo'
        LESSONS = 'lessons', 'Darslar'
        TASKS = 'tasks', 'Vazifalar'
        PAYMENTS = 'payments', "To'lov"
        ACCOUNT = 'account', 'Hisob'
        FEEDBACK = 'feedback', 'Taklif'

    user = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='support_tickets')
    subject = CharField(max_length=200)
    status = CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    number = PositiveIntegerField(unique=True, help_text="Ekranda ko'rinadigan raqam (#1042)")
    category = CharField(max_length=10, choices=Category.choices, default=Category.TECH)
    device_info = JSONField(default=dict, blank=True, help_text="Foydalanuvchi ruxsat bergan qurilma ma'lumoti (support uchun)")
    user_seen_at = DateTimeField(null=True, blank=True, help_text="Egasi murojaatni oxirgi marta ochgan payt (o'qilmagan javob uchun)")
    rating_stars = PositiveSmallIntegerField(null=True, blank=True)
    rating_tags = JSONField(default=list, blank=True)
    rating_comment = CharField(max_length=500, blank=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'#{self.number} {self.subject} · {self.user_id}'


class SupportMessage(TimeStampedUUIDModel):
    ticket = ForeignKey(SupportTicket, CASCADE, related_name='messages')
    author = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='support_messages')
    body = TextField()
    from_staff = BooleanField(default=False)

    class Meta:
        ordering = ['created_at']


class SupportAttachment(TimeStampedUUIDModel):
    """Murojaat xabariga biriktirilgan fayl (PNG/JPG/PDF). Faqat himoyalangan endpoint orqali beriladi."""

    message = ForeignKey(SupportMessage, CASCADE, related_name='attachments')
    file = FileField(upload_to=support_file_path)
    name = CharField(max_length=255)
    size = PositiveIntegerField(default=0)
    mime = CharField(max_length=100)

    class Meta:
        ordering = ['created_at']


class HelpVideo(TimeStampedUUIDModel):
    class Category(TextChoices):
        START = 'start', 'Boshlash'
        LESSONS = 'lessons', 'Darslar'
        TASKS = 'tasks', 'Vazifalar'
        PAYMENTS = 'payments', "To'lov"
        ACCOUNT = 'account', 'Hisob'
        TECH = 'tech', 'Texnik'

    title = CharField(max_length=200)
    description = CharField(max_length=300, blank=True, default='')
    category = CharField(max_length=10, choices=Category.choices, blank=True, default='')
    url = URLField(max_length=500)
    duration_seconds = PositiveIntegerField(default=0)
    role = CharField(max_length=16, blank=True, default='', help_text="Bo'sh = hamma uchun; teacher/student/parent")
    order = PositiveSmallIntegerField(default=0)
    is_active = BooleanField(default=True)

    class Meta:
        ordering = ['order', 'created_at']


class FaqItem(TimeStampedUUIDModel):
    question = CharField(max_length=300)
    answer = TextField()
    role = CharField(max_length=16, blank=True, default='', help_text="Bo'sh = hamma uchun; teacher/student/parent")
    order = PositiveSmallIntegerField(default=0)
    is_active = BooleanField(default=True)

    class Meta:
        ordering = ['order', 'created_at']


class HelpConfig(TimeStampedUUIDModel):
    """Yordam markazi sozlamalari (bitta qator; admin panelda tahrirlanadi): kontaktlar, ish vaqti, fayl chegarasi."""

    class OnlineMode(TextChoices):
        AUTO = 'auto', "Ish vaqtiga qarab"
        ON = 'on', 'Doim onlayn'
        OFF = 'off', 'Doim oflayn'

    online_mode = CharField(max_length=4, choices=OnlineMode.choices, default=OnlineMode.AUTO)
    work_days = CharField(max_length=20, default='0,1,2,3,4,5', help_text="Ish kunlari: 0=Dushanba ... 6=Yakshanba, vergul bilan")
    work_start = TimeField(default='09:00')
    work_end = TimeField(default='21:00')
    hours = CharField(max_length=100, blank=True, default='Du–Sha, 9:00–21:00', help_text="Ekranda ko'rinadigan ish vaqti matni")
    reply_minutes = PositiveSmallIntegerField(default=10)
    telegram = CharField(max_length=100, blank=True, default='')
    telegram_url = URLField(max_length=300, blank=True, default='')
    phone = CharField(max_length=40, blank=True, default='')
    attachments_max_mb = PositiveSmallIntegerField(default=10, help_text="0 = fayl biriktirish o'chiq")
    attachments_max_files = PositiveSmallIntegerField(default=5)

    class Meta:
        verbose_name = 'Yordam markazi sozlamalari'
        verbose_name_plural = 'Yordam markazi sozlamalari'

    @classmethod
    def get(cls) -> 'HelpConfig':
        config = cls.objects.order_by('created_at').first()
        if config is None:
            config = cls.objects.create()
            config.refresh_from_db()  # vaqt maydonlari matn emas, `time` bo'lib qolsin
        return config

    def __str__(self):
        return 'Yordam markazi sozlamalari'


class HelpArticleFeedback(TimeStampedUUIDModel):
    """«Maqola foydali bo'ldimi?» javobi. Bir foydalanuvchi bitta maqolaga bitta javob (yangisi eskisini almashtiradi)."""

    class Reason(TextChoices):
        OUTDATED = 'outdated', 'Eskirgan'
        UNCLEAR = 'unclear', 'Tushunarsiz'
        DIFFERENT = 'different', "Boshqa narsa kerak edi"
        OTHER = 'other', 'Boshqa'

    user = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='help_feedback')
    article = CharField(max_length=64, db_index=True)
    helpful = BooleanField()
    reason = CharField(max_length=10, choices=Reason.choices, blank=True, default='')
    comment = CharField(max_length=500, blank=True, default='')
    language = CharField(max_length=5, blank=True, default='')

    class Meta:
        ordering = ['-updated_at']
        constraints = [UniqueConstraint(fields=['user', 'article'], name='help_feedback_one_per_user_article')]
