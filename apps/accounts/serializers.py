import re
from datetime import date

from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from apps.core.text import clean_text
from apps.core.uploads import check_picture
from . import selectors
from .models import Consent, ParentChildLink, TeacherCertificate, User


PHONE_RE = re.compile(r'^\+?[0-9][0-9 ()-]{5,18}$')


def clean_phone(value: str) -> str:
    value = clean_text(value, 'phone')
    if value and not PHONE_RE.match(value):
        raise serializers.ValidationError(_("Telefon raqami noto'g'ri (masalan +998901234567)."))
    return value


class UsernameFreeValidator(UniqueValidator):
    """`Kamron` bor bo'lsa `kamron` ham band: kirishda harf kattaligi farq qilmaydi. Profilni o'z loginini o'zgartirmay saqlash
    esa doim o'tadi (faqat harfi bilan farq qiladigan eski loginlar bo'lishi mumkin)."""

    def __init__(self):
        super().__init__(queryset=User.objects.all(), message=_('Bu login band.'), lookup='iexact')

    def __call__(self, value, serializer_field):
        instance = getattr(serializer_field.parent, 'instance', None)
        if getattr(instance, 'username', None) != value:
            super().__call__(value, serializer_field)


def username_validators():
    """Band login uchun aniq, `username` kaliti ostidagi xabar (mobil ilova
    maydon xatosini shu kalit bo'yicha ko'rsatadi). Model maydonining
    standart xabari inglizcha ("A user with that username already exists.")."""
    return [
        UnicodeUsernameValidator(),
        # Login email bilan adashmasligi uchun (kirishda `@` li yozuv email deb qaraladi). Eski loginlar o'zgarmaydi.
        RegexValidator(r'^[^@]*$', message=_("Loginda '@' belgisi bo'lmasin (email alohida maydonda yoziladi).")),
        UsernameFreeValidator(),
    ]


class CertificateSerializer(serializers.ModelSerializer):
    """`verified` (eski mijozlar uchun) — `status == 'verified'` bilan bir xil."""

    verified = serializers.SerializerMethodField()

    class Meta:
        model = TeacherCertificate
        fields = [
            'id', 'file', 'title', 'issuer', 'issued_year', 'status', 'reject_reason', 'verified', 'verified_at', 'created_at',
        ]
        read_only_fields = ['id', 'status', 'reject_reason', 'verified', 'verified_at', 'created_at']

    def get_verified(self, obj) -> bool:
        return obj.status == TeacherCertificate.Status.VERIFIED

    def validate_issued_year(self, value):
        from datetime import date

        if value is not None and not (1950 <= value <= date.today().year + 1):
            raise serializers.ValidationError(_("Yil noto'g'ri."))
        return value


class AdminCertificateSerializer(CertificateSerializer):
    """Admin tekshiruv ro'yxati: sertifikat + egasi."""

    owner = serializers.SerializerMethodField()

    class Meta(CertificateSerializer.Meta):
        fields = CertificateSerializer.Meta.fields + ['owner']

    def get_owner(self, obj) -> dict:
        teacher = obj.teacher
        request = self.context.get('request')
        avatar = teacher.avatar.url if teacher.avatar else None
        return {
            'id': str(teacher.id), 'name': teacher.get_full_name() or teacher.username, 'username': teacher.username,
            'role': teacher.role, 'avatar': request.build_absolute_uri(avatar) if (avatar and request) else avatar,
        }


class UserSerializer(serializers.ModelSerializer):
    """O'qituvchi uchun `avg_rating`/`rating_count` — barcha darslari bo'yicha
    umumiy reyting (boshqa rollarda `null`, apps.lessons.LessonRating asosida
    hisoblanadi — selectors.teacher_rating_stats). `certificates` ham xuddi
    shunday — faqat o'qituvchida, boshqa rollarda bo'sh ro'yxat.

    `phone` va `invite_code` standart holda `null`: bu serializer chat, kurs katalogi, bildirishnoma kabi begonalar ko'radigan
    joylarda ishlatiladi. Haqli ko'ruvchi uchun `ContactUserSerializer` (o'z yozuvini esa foydalanuvchi doim to'liq ko'radi)."""

    show_contacts = False

    avg_rating = serializers.SerializerMethodField()
    rating_count = serializers.SerializerMethodField()
    certificates = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'first_name', 'last_name', 'role', 'phone', 'invite_code', 'avatar',
            'avg_rating', 'rating_count', 'certificates', 'is_approved', 'preferred_language',
            'lesson_reminder_minutes',
        ]
        read_only_fields = ['role', 'invite_code', 'is_approved']
        extra_kwargs = {'username': {'validators': username_validators()}}

    def to_representation(self, obj):
        data = super().to_representation(obj)
        viewer = getattr(self.context.get('request'), 'user', None)
        if not self.show_contacts and getattr(viewer, 'pk', None) != obj.pk:
            data.update({key: None for key in ('phone', 'invite_code') if key in data})
        return data

    def get_certificates(self, obj):
        if obj.role != User.Role.TEACHER:
            return []
        # Bir so'rov ichida bir xil o'qituvchi ko'p qatorda uchraydi (kurslar/bildirishnomalar/chat ro'yxati) — bir marta o'qiymiz
        cache = self.context.setdefault('_teacher_certificates', {})
        if obj.pk not in cache:
            request = self.context.get('request')
            certificates = obj.certificates.all()
            viewer = getattr(request, 'user', None)
            if getattr(viewer, 'pk', None) != obj.pk:
                # Boshqalarga (o'quvchi, ota-ona...) faqat TASDIQLANGAN sertifikatlar ko'rinadi; egasi hammasini ko'radi
                certificates = certificates.filter(status=TeacherCertificate.Status.VERIFIED)
            cache[obj.pk] = CertificateSerializer(certificates, many=True, context={'request': request}).data
        return cache[obj.pk]

    def validate_lesson_reminder_minutes(self, value):
        if value > 1440:  # 0 — eslatma kerak emas; ko'pi bir sutka
            raise serializers.ValidationError(_("0 dan 1440 daqiqagacha (24 soat) bo'lishi kerak."))
        return value

    def _rating_stats(self, obj):
        if not hasattr(obj, '_rating_stats_cache'):
            if obj.role != User.Role.TEACHER:
                obj._rating_stats_cache = {'avg_rating': None, 'rating_count': None}
            else:
                cache = self.context.setdefault('_teacher_ratings', {})
                if obj.pk not in cache:
                    cache[obj.pk] = selectors.teacher_rating_stats(obj)
                obj._rating_stats_cache = cache[obj.pk]
        return obj._rating_stats_cache

    def get_avg_rating(self, obj):
        return self._rating_stats(obj)['avg_rating']

    def get_rating_count(self, obj):
        return self._rating_stats(obj)['rating_count']


class ContactUserSerializer(UserSerializer):
    """`UserSerializer` + telefon va taklif kodi. Faqat haqli ko'ruvchiga: admin, tasdiqlangan ota-ona/farzand, guruh o'qituvchisi."""

    show_contacts = True


class LinkedAccountSerializer(serializers.ModelSerializer):
    """Xuddi shu telefon raqamidagi BOSHQA akkaunt — qisqa ko'rinish (to'liq
    UserSerializer emas — reyting/sertifikat kabi og'ir maydonlar shart emas)."""

    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'role']


class MeSerializer(ContactUserSerializer):
    """`/auth/me/` uchun — UserSerializer + `linked_accounts` (faqat o'zining
    profilida ko'rinadi, boshqa joyda UserSerializer ishlatilganda yo'q —
    boshqa foydalanuvchining telefon-egalari ro'yxati oshkor bo'lmasligi uchun)."""

    linked_accounts = serializers.SerializerMethodField()
    # Akkauntni almashtirish oynasi uchun (2026-11-12): hali ochilmagan rollar (`switch-role` bilan ochiladi) va telefon yo'qligi sababli
    # almashtirib bo'lmasligi. Telefon ham, tasdiqlangan email ham yo'q bo'lsa `available_roles` bo'sh, `role_switch_blocked` = "phone_required";
    # o'zi o'quvchi bo'lib kirgan (boshqa akkaunti yo'q) bo'lsa — "student_not_allowed".
    available_roles = serializers.SerializerMethodField()
    role_switch_blocked = serializers.SerializerMethodField()
    # Profil maydonlari faqat o'zining profilida (boshqalarga — chat, kurs ro'yxati — chiqmaydi: email/bio oshkor bo'lmasin)
    email = serializers.EmailField(required=False, allow_blank=True, max_length=254)
    # Mavjud foydalanuvchini emailni qo'shib tasdiqlashga undash: `email_setup_required` — tasdiqlangan email yo'q (va talab yoqilgan);
    # `email_setup_deadline` — shu sanadan keyin majburiy (null = muhlat yo'q, faqat eslatma)
    email_setup_required = serializers.SerializerMethodField()
    email_setup_deadline = serializers.SerializerMethodField()
    bio = serializers.CharField(required=False, allow_blank=True, max_length=1000)
    experience_years = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=80)

    # email qo'shish/almashtirish oynasida "Joriy parol" maydoni faqat shu `true` bo'lsa ko'rsatiladi
    email_password_required = serializers.SerializerMethodField()

    def get_email_password_required(self, obj) -> bool:
        return bool(obj.email_ever_verified and obj.has_usable_password())

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + [
            'email_password_required', 'linked_accounts', 'available_roles', 'role_switch_blocked', 'email', 'middle_name', 'birth_date', 'city', 'bio', 'experience_years', 'subject',
            'parent_phone', 'password_changed_at', 'two_factor_enabled', 'notify_messages', 'notify_email',
            'email_verified', 'phone_verified', 'phone_verified_at', 'target_band', 'theme', 'text_size', 'app_tour_seen',
            'grade', 'must_change_password', 'notify_child_absent', 'notify_child_new_device', 'notify_homework_due',
            'muted_kinds', 'can_create_tests', 'email_setup_required', 'email_setup_deadline',
        ]
        # `phone` — faqat `me/phone/request|confirm` (joriy parol + SMS kod) orqali o'zgaradi (2026-12-06 audit)
        read_only_fields = UserSerializer.Meta.read_only_fields + [
            'phone', 'parent_phone', 'password_changed_at', 'two_factor_enabled', 'email_verified', 'phone_verified',
            'phone_verified_at', 'must_change_password', 'can_create_tests',
        ]

    def get_email_setup_required(self, obj) -> bool:
        from django.conf import settings

        return bool(settings.REGISTER_REQUIRES_EMAIL and not obj.email_verified and not obj.email_exempt)

    def get_email_setup_deadline(self, obj):
        from django.conf import settings

        return (settings.EMAIL_SETUP_DEADLINE or None) if self.get_email_setup_required(obj) else None

    def validate_muted_kinds(self, value):
        if not isinstance(value, list) or len(value) > 50 or any(not isinstance(k, str) or not 0 < len(k) <= 32 for k in value):
            raise serializers.ValidationError(_("Bildirishnoma turlari ro'yxati (har biri 1-32 belgi, ko'pi bilan 50 ta) kerak."))
        return list(dict.fromkeys(value))

    def validate_email(self, value):
        from . import services

        value = (value or '').strip().lower()
        if value and services.email_taken(value, exclude=self.instance):
            raise serializers.ValidationError(services.EMAIL_TAKEN_MESSAGE)
        # profil orqali email yozilmaydi (parol va kod tekshiruvini aylanib o'tmaslik uchun); o'zgarmagan qiymat qabul qilinadi
        if value != (self.instance.email or '').strip().lower():
            raise serializers.ValidationError(_("Email faqat tasdiqlash kodi orqali o'zgartiriladi."))
        return self.instance.email

    def validate_target_band(self, value):
        if value is not None and not 0 <= value <= 1600:
            raise serializers.ValidationError(_("Maqsad ball 0 dan 1600 gacha bo'lishi kerak."))
        return value

    def validate_avatar(self, value):
        """Rasm: JPEG/PNG/WebP, ko'pi bilan 10 MB (bo'sh qiymat — rasmni o'chiradi)."""
        return check_picture(value, max_mb=10)

    def validate_theme(self, value):
        if value not in ('light', 'dark', 'system'):
            raise serializers.ValidationError(_("light, dark yoki system."))
        return value

    def validate_text_size(self, value):
        if value not in ('small', 'medium', 'large'):
            raise serializers.ValidationError(_("small, medium yoki large."))
        return value

    def update(self, instance, validated_data):
        """Telefon o'zgarsa yangi raqam tasdiqlanmagan hisoblanadi."""
        from apps.core.sms import normalize_phone

        if 'phone' in validated_data and normalize_phone(validated_data['phone'] or '') != normalize_phone(instance.phone or ''):
            instance.phone_verified = False
            instance.phone_verified_at = None
        return super().update(instance, validated_data)

    def validate_birth_date(self, value):
        if value is not None and not (date(1900, 1, 1) <= value <= date.today()):
            raise serializers.ValidationError(_("Tug'ilgan sana noto'g'ri."))
        return value

    def validate_subject(self, value):
        from apps.lessons.models import Course

        value = (value or '').strip()
        if value and value not in Course.Subject.values:
            raise serializers.ValidationError(_("Noma'lum fan."))
        return value

    def validate_city(self, value):
        return (value or '').strip()

    def validate_middle_name(self, value):
        return (value or '').strip()

    def get_linked_accounts(self, obj):
        return LinkedAccountSerializer(selectors.linked_accounts(obj), many=True).data

    def _student_without_links(self, obj) -> bool:
        return obj.role == User.Role.STUDENT and not selectors.linked_accounts(obj).exists()

    def get_available_roles(self, obj) -> list:
        if not selectors.has_switch_contact(obj) or self._student_without_links(obj):
            return []
        existing = {obj.role, *selectors.linked_accounts(obj).values_list('role', flat=True)}
        return [role for role in ('teacher', 'parent', 'student') if role not in existing]

    def get_role_switch_blocked(self, obj):
        if not selectors.has_switch_contact(obj):
            return 'phone_required'  # telefon ham, tasdiqlangan email ham yo'q
        return 'student_not_allowed' if self._student_without_links(obj) else None


class RegisterSerializer(serializers.ModelSerializer):
    """Ochiq ro'yxatdan o'tish — o'qituvchi, ota-ona yoki o'quvchi.

    O'quvchi o'zi ro'yxatdan o'tsa ham, ota-ona hali bog'lanmagan (rozilik
    oqimi keyinroq — `invite_code` orqali)."""

    password = serializers.CharField(write_only=True, validators=[validate_password])
    role = serializers.ChoiceField(choices=[User.Role.TEACHER, User.Role.PARENT, User.Role.STUDENT])
    # SMS bilan tasdiqlangan raqam uchun bir martalik token (`/auth/register/phone/verify/`); berilmasa telefon tasdiqlanmagan qoladi
    phone_token = serializers.CharField(write_only=True, required=False, allow_blank=True)
    # Emailga kelgan kod bilan tasdiqlangan manzil uchun bir martalik token (`/auth/register/email/verify/`). `REGISTER_REQUIRES_EMAIL`
    # yoqilganda majburiy; shunda `email` ham yuboriladi va tokendagi manzilga mos bo'lishi shart.
    email_token = serializers.CharField(write_only=True, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True, max_length=254)

    class Meta:
        model = User
        fields = ['id', 'username', 'password', 'first_name', 'last_name', 'role', 'phone', 'phone_token', 'email', 'email_token', 'is_approved']
        read_only_fields = ['is_approved']
        extra_kwargs = {'username': {'validators': username_validators()}}

    def validate_email(self, value):
        return (value or '').strip().lower()


class ChildCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    parent_phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    # Faqat o'qituvchi yaratganda: shu (o'z) kursiga darhol qo'shiladi
    course_id = serializers.UUIDField(required=False, write_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'password', 'first_name', 'last_name', 'parent_phone', 'course_id', 'invite_code', 'grade', 'must_change_password']
        read_only_fields = ['invite_code', 'must_change_password']
        extra_kwargs = {'username': {'validators': username_validators()}}

    def validate_parent_phone(self, value):
        return clean_phone(value)


class _PhoneOrEmailSerializer(serializers.Serializer):
    """Parolni tiklash: `phone` (SMS) YOKI `email` (tasdiqlangan manzilga kod) — ikkalasidan bittasi shart."""

    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    email = serializers.CharField(max_length=254, required=False, allow_blank=True)

    def validate(self, attrs):
        phone, email = (attrs.get('phone') or '').strip(), (attrs.get('email') or '').strip()
        if not phone and not email:
            raise serializers.ValidationError({'email': _('Telefon raqam yoki email kiriting.')})
        return {'email': email} if email else {'phone': phone}


class PasswordResetRequestSerializer(_PhoneOrEmailSerializer):
    pass


class PasswordResetVerifySerializer(_PhoneOrEmailSerializer):
    code = serializers.CharField(max_length=10)

    def validate(self, attrs):
        return {**super().validate(attrs), 'code': attrs['code']}


class PasswordResetConfirmSerializer(serializers.Serializer):
    reset_token = serializers.CharField(max_length=200)
    password = serializers.CharField(write_only=True)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)


class LinkSerializer(serializers.ModelSerializer):
    """Bog'lanish + farzand haqida qisqa ma'lumot. `last_seen_at` / `is_online` faqat TASDIQLANGAN bog'lanishda (so'rov
    kutilayotganda ota-ona o'quvchining onlayn holatini ko'rmaydi); `expires_at` — faqat PENDING so'rovda."""

    parent = ContactUserSerializer(read_only=True)
    student = ContactUserSerializer(read_only=True)
    grade = serializers.SerializerMethodField()
    courses_count = serializers.SerializerMethodField()
    last_seen_at = serializers.SerializerMethodField()
    is_online = serializers.SerializerMethodField()
    expires_at = serializers.DateTimeField(read_only=True)
    reminded_at = serializers.DateTimeField(read_only=True)
    focus_alert_after = serializers.SerializerMethodField()

    class Meta:
        model = ParentChildLink
        fields = [
            'id', 'parent', 'student', 'status', 'created_at', 'responded_at', 'grade', 'courses_count',
            'last_seen_at', 'is_online', 'expires_at', 'reminded_at', 'focus_alert_after',
        ]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if obj.status != ParentChildLink.Status.APPROVED:  # so'rov yuborgan har kim o'quvchining telefonini ko'rmasin
            viewer = getattr(self.context.get('request'), 'user', None)
            for side in ('parent', 'student'):
                if getattr(viewer, 'pk', None) != getattr(obj, f'{side}_id'):
                    data[side].update(phone=None, invite_code=None)
        return data

    def get_grade(self, obj) -> str:
        return obj.student.grade

    def get_courses_count(self, obj) -> int | None:
        if obj.status != ParentChildLink.Status.APPROVED:
            return None
        annotated = getattr(obj, '_courses_count', None)
        if annotated is not None:
            return annotated
        from apps.lessons.models import Enrollment

        return Enrollment.objects.filter(student_id=obj.student_id, status=Enrollment.Status.APPROVED).count()

    def get_focus_alert_after(self, obj) -> int | None:
        """Necha marta darsdan chiqqanda xabar kelishi — kuzatuvchining o'z sozlamasi, boshqalarga `null`."""
        request = self.context.get('request')
        return obj.focus_alert_after if request is not None and request.user.pk == obj.parent_id else None

    def get_last_seen_at(self, obj):
        if obj.status != ParentChildLink.Status.APPROVED or self.context.get('request') is None:
            return None
        if self.context['request'].user.pk != obj.parent_id:
            return None  # o'quvchining o'zi ham, boshqalar ham bu maydonni ota-ona sifatida ko'rmaydi
        return obj.student.last_seen_at

    def get_is_online(self, obj) -> bool | None:
        request = self.context.get('request')
        if obj.status != ParentChildLink.Status.APPROVED or request is None or request.user.pk != obj.parent_id:
            return None  # faqat tasdiqlangan bog'lanishdagi ota-onaga ko'rinadi
        from apps.chat import presence

        return bool(presence.online_ids([obj.student_id]))  # chat sarlavhasi va `presence` hodisasi bilan bir xil qoida


class LinkRequestSerializer(serializers.Serializer):
    """Ikkalasidan biri yetarli: `username` (o'quvchi logini) yoki `invite_code`
    (eski veb ilova hali ishlatadi — o'tish davri uchun saqlangan)."""

    username = serializers.CharField(max_length=150, required=False, allow_blank=True)
    invite_code = serializers.CharField(max_length=12, required=False, allow_blank=True)

    def validate(self, attrs):
        if not (attrs.get('username') or '').strip() and not (attrs.get('invite_code') or '').strip():
            raise serializers.ValidationError(
                {'username': _("O'quvchi logini yoki taklif kodini kiriting.")},
            )
        return attrs


class LinkRespondSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['approve', 'decline'])


class ConsentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Consent
        fields = ['id', 'student', 'kind', 'granted', 'updated_at']
        read_only_fields = ['updated_at']
        # (student, kind) yagona: POST mavjud rozilikni YANGILAYDI (services.set_consent: update_or_create). Model cheklovidan
        # kelgan UniqueTogetherValidator ni o'chiramiz, aks holda rozilikni ikkinchi marta o'zgartirib bo'lmasdi (400).
        validators = []
