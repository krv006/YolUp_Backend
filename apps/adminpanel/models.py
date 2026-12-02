"""Admin panel (`stats-yolup`): tariflar, o'qituvchi obunalari, oylik snapshot va admin bildirishnomalarining "o'qilgan" belgisi.

To'lov tizimi yo'q: obunani admin qo'lda "tarifga o'tkazadi" (`services.move_plan`), summa `narx x oylar` bo'lib hisoblanadi.
Limitlar (`max_students`...) HISOBOT va ogohlantirish uchun; ular o'qituvchining kurs/o'quvchi qo'shishini TO'SMAYDI.
"""
from django.conf import settings
from django.db.models import (
    CASCADE, PROTECT, CharField, DateField, ForeignKey, JSONField, OneToOneField, PositiveIntegerField, PositiveSmallIntegerField,
    TextChoices, UniqueConstraint,
)

from apps.core.models import TimeStampedUUIDModel

PAID_PLANS = ('start', 'pro', 'business')
PLAN_ORDER = ('start', 'pro', 'business', 'demo')


class Plan(TimeStampedUUIDModel):
    key = CharField(max_length=12, unique=True)  # start | pro | business | demo
    name = CharField(max_length=60)
    price_monthly = PositiveIntegerField(default=0)            # USD / o'qituvchi / oy
    trial_days = PositiveSmallIntegerField(null=True, blank=True)  # faqat demo
    max_students = PositiveIntegerField(null=True, blank=True)     # null = cheklanmagan
    max_groups = PositiveIntegerField(null=True, blank=True)
    group_size = PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['price_monthly']

    def __str__(self):
        return self.name


class TeacherSubscription(TimeStampedUUIDModel):
    class Source(TextChoices):
        INSTAGRAM = 'instagram', 'Instagram'
        TELEGRAM = 'telegram', 'Telegram'
        REFERRAL = 'referral', 'Tavsiya'
        OTHER = 'other', 'Boshqa'

    teacher = OneToOneField(settings.AUTH_USER_MODEL, CASCADE, related_name='subscription')
    plan = ForeignKey(Plan, PROTECT, related_name='subscriptions')
    source = CharField(max_length=12, choices=Source.choices, default=Source.OTHER)
    joined_at = DateField()
    trial_started_at = DateField(null=True, blank=True)
    trial_ends_at = DateField(null=True, blank=True)       # faqat demo; pullik tarifga o'tganda tozalanadi
    activated_at = DateField(null=True, blank=True)        # joriy pullik davr boshlangan sana
    paid_until = DateField(null=True, blank=True)
    months_paid = PositiveIntegerField(default=0)          # butun tarix bo'yicha
    total_paid = PositiveIntegerField(default=0)           # USD, butun tarix bo'yicha

    def __str__(self):
        return f'{self.teacher_id} -> {self.plan.key}'


class PlanPayment(TimeStampedUUIDModel):
    """Tarifga o'tkazish jurnali (har `move-plan` bitta qator)."""

    teacher = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='plan_payments')
    plan = ForeignKey(Plan, PROTECT, related_name='payments')
    months = PositiveSmallIntegerField()
    amount = PositiveIntegerField()  # USD
    activated_at = DateField()
    paid_until = DateField()

    class Meta:
        ordering = ['-created_at']


class PlanSnapshot(TimeStampedUUIDModel):
    """Kunlik ko'rsatkichlar ("o'tgan oyga nisbatan" farqlar uchun). Admin umumiy ko'rinishni ochganda bugungisi yoziladi
    (`manage.py snapshot_plans` ham bor)."""

    date = DateField(unique=True)
    teachers_total = PositiveIntegerField(default=0)
    mrr = PositiveIntegerField(default=0)
    students = PositiveIntegerField(default=0)
    hours_total = PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-date']


class AdminNotificationRead(TimeStampedUUIDModel):
    """Admin bildirishnomalari avtomatik (hodisalardan) hisoblanadi; "o'qilgan" belgisi shu yerda, admin bo'yicha saqlanadi."""

    admin = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='admin_notifications_read')
    key = CharField(max_length=160)

    class Meta:
        constraints = [UniqueConstraint(fields=['admin', 'key'], name='adminpanel_one_read_per_admin_key')]
