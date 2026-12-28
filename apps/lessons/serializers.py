from datetime import timedelta

from django.db.models import OuterRef
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.core.limits import MAX_NOTE, check_ahead
from apps.core.uploads import check_picture
from apps.accounts.models import User
from apps.accounts.serializers import ContactUserSerializer, UserSerializer
from apps.quizzes.models import Quiz

from . import selectors
from .models import Attendance, Course, Enrollment, FocusEvent, Lesson, LessonRating, LessonRecording


ATTENDANCE_OPENS_MINUTES = 10


class _OptionalBoolean(serializers.BooleanField):
    """Multipart/form so'rovda yuborilmagan bayroq `false` bo'lib ketmasin (avatar yuklaydigan mijozlar multipart yuboradi)."""

    default_empty_html = serializers.empty


class CourseSerializer(serializers.ModelSerializer):
    teacher = UserSerializer(read_only=True)
    is_listed = _OptionalBoolean(required=False)
    student_count = serializers.SerializerMethodField()
    my_status = serializers.SerializerMethodField()
    is_language_subject = serializers.SerializerMethodField()
    subject_label = serializers.SerializerMethodField()
    # O'qituvchi uchun: joriy oy to'lamagan o'quvchilar soni (+ muddati o'tganlari); boshqalarga null
    unpaid_count = serializers.SerializerMethodField()
    overdue_count = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = [
            'id', 'teacher', 'title', 'subject', 'subject_label', 'description',
            'is_active', 'student_count', 'my_status', 'is_language_subject', 'created_at',
            'lessons_per_week', 'monthly_fee', 'avatar', 'kind',
            'payment_day', 'payment_reminder_days', 'unpaid_count', 'overdue_count', 'is_listed',
        ]
        read_only_fields = ['is_active', 'kind']
        extra_kwargs = {
            'lessons_per_week': {'min_value': 1, 'max_value': 14},
            'monthly_fee': {'min_value': 0, 'max_value': 1_000_000_000},
            'payment_day': {'min_value': 1, 'max_value': 28, 'allow_null': True},
            'description': {'max_length': MAX_NOTE},
        }

    def validate_payment_reminder_days(self, value):
        from .payments import REMINDER_CHOICES

        if not isinstance(value, list) or any(not isinstance(d, int) or isinstance(d, bool) or d not in REMINDER_CHOICES for d in value):
            raise serializers.ValidationError(_("Eslatma kunlari: 3, 5 va/yoki 7 (ro'yxat)."))
        return sorted(set(value), reverse=True)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        days = attrs.get('payment_reminder_days', getattr(self.instance, 'payment_reminder_days', None))
        day = attrs.get('payment_day', getattr(self.instance, 'payment_day', None))
        if days and not day:
            raise serializers.ValidationError({'payment_day': _("Eslatma uchun avval to'lov kunini belgilang (1-28).")})
        return attrs

    def _unpaid(self, obj):
        user = getattr(self.context.get('request'), 'user', None)
        if user is None or obj.teacher_id != getattr(user, 'id', None):
            return None
        cache = self.context.setdefault('_unpaid_counts', {})
        if 'data' not in cache:
            from .payments import unpaid_counts_for_teacher

            cache['data'] = unpaid_counts_for_teacher(user)
        return cache['data'].get(obj.pk, {'unpaid': 0, 'overdue': 0})

    def get_unpaid_count(self, obj) -> int | None:
        row = self._unpaid(obj)
        return None if row is None else row['unpaid']

    def get_overdue_count(self, obj) -> int | None:
        row = self._unpaid(obj)
        return None if row is None else row['overdue']

    def validate_avatar(self, value):
        """Rasm: JPEG/PNG/WebP, ko'pi bilan 5 MB (bo'sh qiymat — rasmni o'chiradi)."""
        return check_picture(value, max_mb=5)

    def get_student_count(self, obj) -> int:
        if hasattr(obj, 'list_student_count'):
            return obj.list_student_count
        return obj.enrollments.filter(status=Enrollment.Status.APPROVED).count()

    def get_subject_label(self, obj) -> str:
        """`subject` — barqaror kod (masalan `'chemistry'`), frontend uchun
        emas. `subject_label` esa so'rovning `Accept-Language`iga (uz/ru/en)
        mos tarjima qilingan ko'rsatiladigan nom."""
        return obj.get_subject_display()

    def get_is_language_subject(self, obj) -> bool:
        """Til fani (ingliz/rus/turk) bo'lsa true — frontend vazifa
        yaratishda "tekshiruv turi" (writing/reading/listening/speaking)
        maydonini faqat shu holatda ko'rsatishi kerak."""
        return obj.subject in (
            Course.Subject.ENGLISH, Course.Subject.RUSSIAN, Course.Subject.TURKISH,
            Course.Subject.GERMAN, Course.Subject.FRENCH, Course.Subject.ARABIC,
            Course.Subject.CHINESE, Course.Subject.KOREAN, Course.Subject.JAPANESE,
        )

    def get_my_status(self, obj) -> str | None:
        """So'rov yuborgan foydalanuvchining shu kursdagi yozilish holati (katalog uchun)."""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        if hasattr(obj, 'my_enrollments'):
            return obj.my_enrollments[0].status if obj.my_enrollments else None
        enrollment = obj.enrollments.filter(student=request.user).first()
        return enrollment.status if enrollment else None


class LessonSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source='course.title', read_only=True)
    avg_rating = serializers.SerializerMethodField()
    rating_count = serializers.SerializerMethodField()
    # Mavjud testni shu darsga biriktirish — yozish uchun (Quiz'ning o'zida
    # `lesson` FK bor, Lesson'da emas, shuning uchun bu maydon Lesson modelida
    # yo'q — `views.perform_create`/`perform_update` uni alohida qo'llaydi).
    quiz = serializers.PrimaryKeyRelatedField(
        queryset=Quiz.objects.all(), required=False, allow_null=True, write_only=True,
    )
    # O'qish uchun — hozir shu darsga biriktirilgan test (bo'lsa) id'si.
    quiz_id = serializers.SerializerMethodField()
    # Darslar ro'yxati kartalari uchun (qo'shimcha so'rovsiz): kursdagi o'quvchilar soni; tugagan darsda ishtirokchilar
    # soni va davomat foizi; jonli darsda hozir qo'shilganlar soni; darsga biriktirilgan vazifa
    students_count = serializers.SerializerMethodField()
    participants_count = serializers.SerializerMethodField()
    attendance_rate = serializers.SerializerMethodField()
    joined_count = serializers.SerializerMethodField()
    # Shu darsda barcha o'quvchilar oynadan necha marta chiqqan (faqat o'qituvchi/admin ko'radi, boshqalarga null)
    focus_exits = serializers.SerializerMethodField()
    assignment = serializers.SerializerMethodField()
    # O'quvchi uchun (boshqa rollarda null): o'zi qo'ygan baho va qatnashgani (faqat tugagan darsda true/false)
    my_rating = serializers.SerializerMethodField()
    attended = serializers.SerializerMethodField()
    # Jonli darsda yozuv haqiqatan ketyaptimi (REC belgisi shunga qarab); `recording_started_at` — boshlangan vaqt
    recording_active = serializers.SerializerMethodField()
    # Yozuvi bormi (Materiallar bilan bir xil qoida) va holati: recording | processing | ready | failed | null
    has_recording = serializers.SerializerMethodField()
    recording_status = serializers.SerializerMethodField()
    # Rejadagi tugash payti (boshlanish + davomiylik, uzaytirishlar bilan): taymer va «10 daqiqa qoldi» oynasi uchun
    ends_at = serializers.SerializerMethodField()
    recording_started_at = serializers.SerializerMethodField()
    # Dars HAQIQATDA boshlangan vaqt (birinchi marta jonli bo'lgan); boshlanmagan darsda null. Taymer shundan sanaladi
    began_at = serializers.SerializerMethodField()
    # "Davomat ochiq" kartasi chiqadigan vaqt: dars boshlanishidan ATTENDANCE_OPENS_MINUTES oldin
    attendance_opens_at = serializers.SerializerMethodField()
    # Men qo'ygan shaxsiy eslatma (bo'lmasa false/null)
    has_reminder = serializers.SerializerMethodField()
    reminder_minutes = serializers.SerializerMethodField()
    # Guruhdagi tartib raqami ("N-dars"); mavzusiz darslar bir xil nom bilan chiqmasin. Ro'yxat/ko'rishdan tashqarida null
    number = serializers.SerializerMethodField()
    # Vaqti o'tib ketgan, hech kim boshlamagan `scheduled` dars (tugash vaqti o'tgan): jadvalda "o'tkazib yuborilgan" deb ko'rsating
    is_missed = serializers.SerializerMethodField()
    # Dars shu vaqt oralig'ini band qiladimi: faqat `scheduled` va `live`. Tugagan/bekor darsni band deb hisoblamang
    blocks_slot = serializers.SerializerMethodField()

    class Meta:
        model = Lesson
        fields = [
            'id', 'course', 'course_title', 'title', 'note', 'starts_at',
            'duration_min', 'ends_at', 'began_at', 'status', 'room_name', 'created_at',
            'avg_rating', 'rating_count', 'quiz', 'quiz_id', 'recurrence', 'recurrence_id',
            'students_count', 'participants_count', 'attendance_rate', 'joined_count', 'focus_exits', 'assignment',
            'my_rating', 'attended', 'recording_active', 'recording_started_at', 'post_recording',
            'has_recording', 'recording_status',
            'attendance_opens_at', 'has_reminder', 'reminder_minutes', 'number', 'is_missed', 'blocks_slot',
        ]
        read_only_fields = ['room_name', 'status', 'recurrence_id', 'post_recording']
        extra_kwargs = {
            'duration_min': {'min_value': 1, 'max_value': 720},  # 0 va 100000 daqiqalik dars bo'lmaydi
            'note': {'max_length': MAX_NOTE},
        }

    def get_ends_at(self, obj) -> str:
        return serializers.DateTimeField().to_representation(obj.starts_at + timedelta(minutes=obj.duration_min))

    def get_began_at(self, obj) -> str | None:
        moment = obj.first_live_at or obj.live_started_at
        return serializers.DateTimeField().to_representation(moment) if moment else None

    def validate_recurrence(self, value):
        """`{freq: 'weekly', weeks: 1..52, weekdays: [0..6]}` — faqat dars YARATILGANDA (seriya ochish) ma'noli."""
        if value in (None, {}):
            return None
        if self.instance is not None:
            return self.instance.recurrence  # mavjud darsning takrorlanishi tahrirlanmaydi
        if not isinstance(value, dict) or value.get('freq', 'weekly') != 'weekly':
            raise serializers.ValidationError(_("Hozircha faqat haftalik takrorlanish (freq=weekly) bor."))
        weeks, weekdays = value.get('weeks'), value.get('weekdays')
        if not isinstance(weeks, int) or isinstance(weeks, bool) or not 1 <= weeks <= 52:
            raise serializers.ValidationError(_("`weeks` 1 dan 52 gacha butun son bo'lishi kerak."))
        if (
            not isinstance(weekdays, list) or not 1 <= len(weekdays) <= 7
            or any(not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in weekdays)
        ):
            raise serializers.ValidationError(_("`weekdays` — hafta kunlari ro'yxati (0=dushanba … 6=yakshanba)."))
        return {'freq': 'weekly', 'weeks': weeks, 'weekdays': sorted(set(weekdays))}

    def validate_starts_at(self, value):
        # O'tgan vaqtga dars qo'shib ham, mavjud darsni ko'chirib ham bo'lmaydi. Vaqti o'zgarmagan (forma eski vaqtni soniyasiz
        # qaytarishi mumkin) o'tgan darsning nomi yoki izohini tahrirlash bloklanmaydi.
        if self.instance is not None and value.replace(second=0, microsecond=0) == self.instance.starts_at.replace(second=0, microsecond=0):
            return self.instance.starts_at
        if value < timezone.now():
            raise serializers.ValidationError(_("Dars boshlanish vaqti o'tgan bo'lishi mumkin emas."))
        return value

    def validate(self, attrs):
        check_ahead(attrs.get('starts_at'), 'starts_at', current=getattr(self.instance, 'starts_at', None))
        quiz = attrs.get('quiz')
        if quiz is not None:
            course = attrs.get('course') or (self.instance.course if self.instance else None)
            if course is not None and quiz.course_id != course.id:
                raise serializers.ValidationError({'quiz': _("Bu test boshqa kursga tegishli.")})
            target_lesson_id = self.instance.id if self.instance else None
            if quiz.lesson_id is not None and quiz.lesson_id != target_lesson_id:
                raise serializers.ValidationError(
                    {'quiz': _('Bu test allaqachon boshqa darsga biriktirilgan.')},
                )
        return attrs

    def get_avg_rating(self, obj) -> float | None:
        from django.db.models import Avg
        result = obj.card_avg_rating if hasattr(obj, 'card_avg_rating') else obj.ratings.aggregate(avg=Avg('stars'))['avg']
        return round(result, 1) if result else None

    def _recording(self, obj):
        if obj.status != Lesson.Status.LIVE:
            return None
        if hasattr(obj, 'card_recording_started'):  # ro'yxat so'rovi oldindan hisoblagan
            return obj.card_recording_started
        recording = getattr(obj, 'recording', None) if obj.pk else None
        if recording is None or recording.status != 'recording':
            return None
        return recording.video_started_at or recording.audio_started_at or recording.created_at  # server yozuvida bo'lak vaqti yo'q

    def get_has_reminder(self, obj) -> bool:
        return getattr(obj, 'my_reminder_minutes', None) is not None

    def get_reminder_minutes(self, obj):
        return getattr(obj, 'my_reminder_minutes', None)

    def get_attendance_opens_at(self, obj):
        from datetime import timedelta

        return obj.starts_at - timedelta(minutes=ATTENDANCE_OPENS_MINUTES) if obj.starts_at else None

    def get_recording_active(self, obj) -> bool:
        if self._recording(obj) is None:
            return False
        if hasattr(obj, 'card_recording_running'):
            return obj.card_recording_running
        return LessonRecording.objects.filter(selectors.recording_running_q(), lesson=obj).exists()

    def get_recording_started_at(self, obj):
        return self._recording(obj)

    def _recording_card(self, obj) -> tuple:
        if hasattr(obj, 'card_has_recording'):  # ro'yxat so'rovi oldindan hisoblagan
            return obj.card_has_recording, obj.card_recording_status
        if not obj.pk or obj.status == Lesson.Status.SCHEDULED:
            return False, None
        # Bu yo'l faqat o'qituvchi amallarining javobida (yaratish, yakunlash, uzaytirish, bekor qilish)
        return selectors.recording_statuses(True).filter(lesson=obj).values_list('listed', 'state').first() or (False, None)

    def get_has_recording(self, obj) -> bool:
        return self._recording_card(obj)[0]

    def get_recording_status(self, obj) -> str | None:
        return self._recording_card(obj)[1]

    def get_my_rating(self, obj) -> int | None:
        return getattr(obj, 'my_rating_value', None)

    def get_attended(self, obj) -> bool | None:
        return getattr(obj, 'my_attended', None)

    def get_quiz_id(self, obj) -> str | None:
        if hasattr(obj, 'card_quiz_id'):  # ro'yxat so'rovi oldindan hisoblagan
            return str(obj.card_quiz_id) if obj.card_quiz_id else None
        quiz = obj.quizzes.first()
        return str(quiz.id) if quiz else None

    # Ro'yxat so'rovi `annotate` qilgan qiymatlarni (`_students` va h.k.) ishlatadi; yakka dars/boshqa joylarda
    # (annotatsiya yo'q) o'zi hisoblaydi — shu tufayli ro'yxatda har dars uchun qo'shimcha so'rov ketmaydi.
    def _students(self, obj) -> int:
        value = getattr(obj, 'card_students', None)
        if value is None:
            value = Enrollment.objects.filter(course_id=obj.course_id, status=Enrollment.Status.APPROVED).filter(
                selectors.counts_for(obj.began_at, lesson=obj, student=OuterRef('student_id')),
            ).count()
        return value or 0

    def _attended(self, obj) -> int:
        value = getattr(obj, 'card_attended', None)
        if value is None:
            value = Attendance.objects.filter(lesson=obj, joined_at__isnull=False).count()
        return value or 0

    def get_number(self, obj) -> int | None:
        if obj.status == Lesson.Status.CANCELLED:
            return None  # bekor qilingan dars raqam olmaydi
        return getattr(obj, 'card_number', None) or None

    def get_is_missed(self, obj) -> bool:
        if obj.status != Lesson.Status.SCHEDULED:
            return False
        return obj.starts_at + timedelta(minutes=obj.duration_min or 0) < timezone.now()

    def get_blocks_slot(self, obj) -> bool:
        return obj.status in (Lesson.Status.SCHEDULED, Lesson.Status.LIVE)

    def get_students_count(self, obj) -> int:
        return self._students(obj)

    def get_participants_count(self, obj) -> int | None:
        return self._attended(obj) if obj.status == Lesson.Status.FINISHED else None

    def get_attendance_rate(self, obj) -> int | None:
        if obj.status != Lesson.Status.FINISHED:
            return None
        students = self._students(obj)
        attended = getattr(obj, 'card_members_attended', None)  # guruhdan chiqib ketganlar foizni 100 dan oshirmasin
        if attended is None:
            attended = selectors.with_attended_members(Lesson.objects.filter(pk=obj.pk), 'n').values_list('n', flat=True).first()
        return round((attended or 0) * 100 / students) if students else 0

    def get_joined_count(self, obj) -> int | None:
        """Jonli darsda hozir xonada turgan o'quvchilar soni (kirgan, hali chiqmagan)."""
        if obj.status != Lesson.Status.LIVE:
            return None
        value = getattr(obj, 'card_present', None)
        if value is None:
            value = Attendance.objects.filter(lesson=obj, joined_at__isnull=False, left_at__isnull=True).count()
        return value or 0

    def get_focus_exits(self, obj) -> int | None:
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user is None or getattr(user, 'role', None) not in (User.Role.TEACHER, User.Role.ADMIN, User.Role.SUPER_ADMIN):
            return None
        value = getattr(obj, 'card_focus_exits', None)
        if value is None:
            value = FocusEvent.objects.filter(lesson=obj, kind=FocusEvent.Kind.EXIT).count()
        return value or 0

    def get_assignment(self, obj) -> dict | None:
        """Darsga biriktirilgan (qoralama bo'lmagan, shu foydalanuvchiga berilgan) birinchi vazifa: `{id, title}`."""
        rows = getattr(obj, 'card_assignments', None)
        if rows is None:
            from apps.homework.models import Assignment
            from apps.homework.selectors import for_viewer

            qs = Assignment.objects.filter(lesson=obj).exclude(status=Assignment.Status.DRAFT)
            request = self.context.get('request')
            if request is not None and request.user.is_authenticated:
                qs = for_viewer(qs, request.user)
            rows = list(qs.order_by('created_at')[:1])
        return {'id': str(rows[0].id), 'title': rows[0].title} if rows else None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        recurrence = data.get('recurrence')
        if isinstance(recurrence, dict) and instance.recurrence_id:
            # Seriya qachon tugaydi: oxirgi darsning sanasi
            last = getattr(instance, 'card_series_end', None)
            if last is None:
                last = Lesson.objects.filter(recurrence_id=instance.recurrence_id).order_by('-starts_at').values_list(
                    'starts_at', flat=True).first()
            data['recurrence'] = {**recurrence, 'ends_on': timezone.localtime(last).date().isoformat() if last else None}
        return data

    def get_rating_count(self, obj) -> int:
        return obj.card_rating_count if hasattr(obj, 'card_rating_count') else obj.ratings.count()


class LessonRatingSerializer(serializers.ModelSerializer):
    student = UserSerializer(read_only=True)
    # "Mening baholarim" ro'yxati: izoh ostida guruh va dars nomi
    lesson_title = serializers.SerializerMethodField()
    course_title = serializers.CharField(source='lesson.course.title', read_only=True)
    course_id = serializers.UUIDField(source='lesson.course_id', read_only=True)

    class Meta:
        model = LessonRating
        fields = [
            'id', 'lesson', 'lesson_title', 'course_id', 'course_title', 'student', 'stars', 'description', 'created_at',
        ]
        read_only_fields = ['lesson']

    def get_lesson_title(self, obj) -> str:
        return obj.lesson.title or obj.lesson.course.title


class RateLessonSerializer(serializers.Serializer):
    stars = serializers.IntegerField(min_value=1, max_value=5)
    description = serializers.CharField(required=False, allow_blank=True, default='', max_length=2000)


class ScheduleLessonsSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')
    days = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=6),
        min_length=1, max_length=7,
    )
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()
    weeks = serializers.IntegerField(min_value=1, max_value=52)
    start_date = serializers.DateField()
    note = serializers.CharField(required=False, allow_blank=True, default='', max_length=MAX_NOTE)

    def validate(self, data):
        if data['end_time'] <= data['start_time']:
            raise serializers.ValidationError(
                {'end_time': _("Tugash vaqti boshlanish vaqtidan keyin bo'lishi kerak.")},
            )
        if data['start_date'] < timezone.localdate():
            raise serializers.ValidationError(
                {'start_date': _("Boshlanish sanasi o'tgan bo'lishi mumkin emas.")},
            )
        check_ahead(data['start_date'], 'start_date')
        return data


class EnrollmentSerializer(serializers.ModelSerializer):
    student = ContactUserSerializer(read_only=True)
    course_title = serializers.CharField(source='course.title', read_only=True)
    # `invited: true` + `status: pending` — o'qituvchi taklifi, o'quvchi/ota-ona javobini kutyapti
    invited = serializers.SerializerMethodField()
    invited_by = UserSerializer(read_only=True)

    class Meta:
        model = Enrollment
        fields = ['id', 'course', 'course_title', 'student', 'status', 'invited', 'invited_by', 'created_at']

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if obj.invited_by_id and obj.status != Enrollment.Status.APPROVED:
            data['student'].update(phone=None, invite_code=None)  # taklif qilingan begona o'quvchi hali rozi bo'lmagan
        return data

    def get_invited(self, obj) -> bool:
        return obj.invited_by_id is not None


class AttendanceSerializer(serializers.ModelSerializer):
    student = ContactUserSerializer(read_only=True)
    lesson_title = serializers.SerializerMethodField()
    minutes = serializers.IntegerField(read_only=True)
    attention_total = serializers.SerializerMethodField()
    attention_answered = serializers.SerializerMethodField()
    focus_exits = serializers.SerializerMethodField()
    focus = serializers.SerializerMethodField()
    focus_alert = serializers.SerializerMethodField()
    focus_percent = serializers.SerializerMethodField()

    class Meta:
        model = Attendance
        fields = [
            'id', 'lesson', 'lesson_title', 'student', 'joined_at', 'left_at', 'minutes',
            'attention_total', 'attention_answered', 'focus_exits', 'focus', 'focus_alert', 'focus_percent',
            'teacher_note', 'late_reason',
        ]
        read_only_fields = ['teacher_note', 'late_reason']  # faqat PATCH /attendance/<id>/ (o'qituvchi) orqali

    def get_lesson_title(self, obj) -> str:
        return obj.lesson.title or obj.lesson.course.title

    # Ro'yxat ko'rinishi `extras` ni (selectors.attendance_extras) kontekstga beradi — shunda har qator uchun alohida so'rov
    # ketmaydi; yakka qator (extras yo'q) eskicha hisoblanadi.
    def _extras(self):
        return self.context.get('extras')

    def get_attention_total(self, obj) -> int:
        extras = self._extras()
        if extras is not None:
            return extras['checks'].get((obj.lesson_id, obj.student_id), (0, 0))[0]
        return obj.lesson.attention_checks.filter(selectors.asked_checks_q(), student=obj.student).count()

    def get_attention_answered(self, obj) -> int:
        extras = self._extras()
        if extras is not None:
            return extras['checks'].get((obj.lesson_id, obj.student_id), (0, 0))[1]
        return obj.lesson.attention_checks.filter(
            student=obj.student, answered_at__isnull=False,
        ).count()

    @staticmethod
    def _end(obj):
        """Hisob oxiri: chiqqan vaqt; jonli darsda hali chiqmagan bo'lsa — hozir (diqqat foizi dars davomida ham yangilanib tursin)."""
        if obj.left_at:
            return obj.left_at
        return timezone.now() if obj.joined_at and obj.lesson.status == Lesson.Status.LIVE else None

    def _focus(self, obj) -> dict:
        cached = obj.__dict__.get('_focus_summary')
        if cached is None:
            extras = self._extras()
            if extras is not None:
                cached = selectors.focus_summary_from(extras['events'].get((obj.lesson_id, obj.student_id), []), self._end(obj))
            else:
                cached = selectors.focus_summary(obj.lesson, obj.student, end=self._end(obj))
            obj.__dict__['_focus_summary'] = cached
        return cached

    def get_focus_exits(self, obj) -> int:
        """O'quvchi dars davomida necha marta oynadan chiqib ketgani (anti-cheat)."""
        return self._focus(obj)['exits']

    def get_focus(self, obj) -> dict:
        """Chiqish-qaytish tahlili: jami/eng uzun yo'qlik + taymlayn
        (qachon chiqdi, qachon qaytdi, necha sekund turdi)."""
        return self._focus(obj)

    def get_focus_percent(self, obj) -> int | None:
        """Darsda necha foiz vaqt e'tibor bilan o'tirgani: 100 − (oynadan tashqarida bo'lgan vaqt / darsda turgan vaqt).
        Hisoblab bo'lmasa (kirgan/chiqqan vaqt yo'q) — `null`."""
        end = self._end(obj)
        if not obj.joined_at or not end:
            return None
        total = (end - obj.joined_at).total_seconds()
        if total <= 0:
            return None
        away = self._focus(obj).get('away_seconds') or 0
        return max(0, min(100, round(100 - away * 100 / total)))

    def get_focus_alert(self, obj) -> bool:
        """Chegaradan oshib, ota-onaga signal yaratilganmi (FOCUS_PARENT_ALERT_THRESHOLD)."""
        extras = self._extras()
        if extras is not None:
            return (obj.lesson_id, obj.student_id) in extras['alerts']
        return obj.lesson.focus_alerts.filter(student=obj.student).exists()
