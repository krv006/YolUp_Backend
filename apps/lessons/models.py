import uuid

from django.conf import settings
from django.db.models import (
    CASCADE,
    BooleanField,
    CharField,
    DateField,
    DateTimeField,
    ForeignKey,
    ImageField,
    Index,
    JSONField,
    OneToOneField,
    PositiveIntegerField,
    PositiveSmallIntegerField,
    SET_NULL,
    TextChoices,
    TextField,
    UniqueConstraint,
    UUIDField,
)
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import SoftDeleteModel, TimeStampedUUIDModel


class Course(TimeStampedUUIDModel, SoftDeleteModel):
    class Subject(TextChoices):
        # Labellar `gettext_lazy` — `Accept-Language` sarlavhasiga qarab
        # uz/ru/en tarjima qilinadi (`locale/{ru,en}/LC_MESSAGES/django.po`).
        MATH = 'math', _('Matematika')
        PHYSICS = 'physics', _('Fizika')
        ASTRONOMY = 'astronomy', _('Astronomiya')
        CHEMISTRY = 'chemistry', _('Kimyo')
        BIOLOGY = 'biology', _('Biologiya')
        ECOLOGY = 'ecology', _('Ekologiya')
        COMPUTER_SCIENCE = 'computer_science', _('Informatika')
        HISTORY = 'history', _('Tarix')
        GEOGRAPHY = 'geography', _('Geografiya')
        CIVICS = 'civics', _('Huquq asoslari')
        ECONOMICS = 'economics', _('Iqtisodiyot asoslari')
        LITERATURE = 'literature', _('Ona tili va adabiyot')
        MUSIC = 'music', _('Musiqa')
        ART = 'art', _("Tasviriy san'at")
        PHYSICAL_EDUCATION = 'physical_education', _('Jismoniy tarbiya')
        TECHNOLOGY = 'technology', _('Texnologiya')
        CHESS = 'chess', _('Shaxmat')
        ENGLISH = 'english', _('Ingliz tili')
        RUSSIAN = 'russian', _('Rus tili')
        TURKISH = 'turkish', _('Turk tili')
        GERMAN = 'german', _('Nemis tili')
        FRENCH = 'french', _('Fransuz tili')
        ARABIC = 'arabic', _('Arab tili')
        CHINESE = 'chinese', _('Xitoy tili')
        KOREAN = 'korean', _('Koreys tili')
        JAPANESE = 'japanese', _('Yapon tili')
        OTHER = 'other', _('Boshqa')

    class Kind(TextChoices):
        GROUP = 'group', 'Guruh'
        # Speaking club (2026-11-10): o'z chati + jonli mashg'ulotlar. Kurs infratuzilmasidan foydalanadi (chat xonasi, jonli darslar,
        # davomat, yozuvlar); a'zolar o'qituvchi tomonidan darhol qo'shiladi. Oddiy guruh ro'yxatida chiqmaydi (`/clubs/`).
        CLUB = 'club', 'Klub'

    kind = CharField(max_length=8, choices=Kind.choices, default=Kind.GROUP, db_index=True)
    teacher = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='courses')
    title = CharField(max_length=200)
    # Erkin matn EMAS — o'qituvchi tayin ro'yxatdan tanlaydi (2026-09-15: ilgari
    # erkin matn edi, regex bilan aniqlanardi — imlo farqi (Ximiya/kimyo/KIMYO)
    # bo'lsa fan aniqlanmay qolish xavfi bor edi).
    subject = CharField(max_length=100, choices=Subject.choices, default=Subject.OTHER, blank=True)
    description = TextField(blank=True)
    is_active = BooleanField(default=True)
    # Guruh kartasi va to'lov hisoboti uchun: haftasiga nechta dars va oylik to'lov (so'mda). Ixtiyoriy.
    lessons_per_week = PositiveSmallIntegerField(null=True, blank=True)
    # Taklif havolasi (`/courses/{id}/invite-link/`): kod, muddat va qo'shilish tasdiq talab qiladimi
    invite_code = CharField(max_length=12, unique=True, null=True, blank=True)
    invite_expires_at = DateTimeField(null=True, blank=True)
    invite_requires_approval = BooleanField(default=False)
    # Ochiq katalogda (`GET /courses/catalog/`) ko'rinsinmi. `false` — yopiq guruh: faqat taklif havolasi yoki o'qituvchi taklifi bilan
    is_listed = BooleanField(default=True)
    monthly_fee = PositiveIntegerField(null=True, blank=True)
    # To'lov muddati (2026-11-10): har oyning shu kuni (1-28) va necha kun oldin eslatma yuborilsin (3, 5 va/yoki 7)
    payment_day = PositiveSmallIntegerField(null=True, blank=True)
    payment_reminder_days = JSONField(default=list, blank=True)
    # Guruh rasmi (ro'yxatlar, dars kartalari, chat) — ixtiyoriy
    avatar = ImageField(upload_to='course_avatars/', null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} — {self.teacher.username}'

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        update_fields = kwargs.get('update_fields')
        if update_fields is None or 'avatar' in update_fields:
            # Guruh rasmi kursda va chat xonasida DOIM bir xil bo'lsin (ro'yxat/jadval/chat bir xil rasmni ko'rsatadi)
            from apps.chat.models import ChatRoom

            ChatRoom.objects.filter(course_id=self.pk, kind=ChatRoom.Kind.COURSE).exclude(
                image=self.avatar.name or None,
            ).update(image=self.avatar.name or None)


class Enrollment(TimeStampedUUIDModel):
    class Status(TextChoices):
        PENDING = 'pending', 'Kutilmoqda'
        APPROVED = 'approved', 'Tasdiqlangan'
        DECLINED = 'declined', 'Rad etilgan'

    course = ForeignKey('lessons.Course', CASCADE, related_name='enrollments')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='enrollments')
    # O'quvchi/ota-ona so'rovi PENDING bo'lib turadi — kurs o'qituvchisi tasdiqlaganda APPROVED.
    # O'qituvchi o'zi biriktirsa darhol APPROVED (default mavjud yozuvlar uchun ham).
    status = CharField(max_length=10, choices=Status.choices, default=Status.APPROVED, db_index=True)
    # O'qituvchi TAKLIFI (2026-12-06 audit): o'qituvchi notanish o'quvchini qo'shsa yozuv PENDING bo'ladi va o'quvchi yoki
    # tasdiqlangan ota-onasi qabul qilguncha guruhga kirmaydi. NULL — o'quvchining o'zi so'ragan (yoki eski yozuv).
    invited_by = ForeignKey(settings.AUTH_USER_MODEL, SET_NULL, null=True, blank=True, related_name='+')
    # Guruhga HAQIQATDA qabul qilingan payt (APPROVED bo'lgan lahza). Davomat faqat shundan keyingi darslar bo'yicha hisoblanadi:
    # dars tugagandan keyin qo'shilgan o'quvchi o'sha dars uchun "kelmadi" bo'lmaydi. NULL (eski yozuvlar) — `created_at` ishlatiladi.
    joined_at = DateTimeField(null=True, blank=True)
    # Guruhdan chiqib QAYTA qo'shilgan o'quvchi: oxirgi yo'qlik davri [absent_from, absent_to) — shu oraliqdagi darslar unga
    # taalluqli emas ("kelmadi" bo'lmaydi). `joined_at` esa ASL birinchi qo'shilgan payt bo'lib qoladi (`EnrollmentHistory`dan tiklanadi).
    absent_from = DateTimeField(null=True, blank=True)
    absent_to = DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            UniqueConstraint(fields=['course', 'student'], name='unique_course_student'),
        ]

    def save(self, *args, **kwargs):
        if self.status == self.Status.APPROVED and self.joined_at is None:
            now = timezone.now()
            changed = ['joined_at']
            history = EnrollmentHistory.objects.filter(course_id=self.course_id, student_id=self.student_id).first()
            if history is None:
                self.joined_at = now
            else:  # guruhdan chiqib qaytgan: asl birinchi sana tiklanadi, yo'qlik davri belgilanadi
                self.joined_at, self.absent_from, self.absent_to = history.first_joined_at, history.left_at, now
                changed += ['absent_from', 'absent_to']
            fields = kwargs.get('update_fields')
            if fields is not None:
                kwargs['update_fields'] = {*fields, *changed}
        super().save(*args, **kwargs)

    def member_at(self, moment) -> bool:
        """Shu paytda (dars vaqti) o'quvchi guruh a'zosi bo'lganmi: qo'shilgandan keyin va yo'qlik davridan tashqarida."""
        if moment < self.member_since:
            return False
        return not (self.absent_from and self.absent_to and self.absent_from <= moment < self.absent_to)

    @property
    def member_since(self):
        return self.joined_at or self.created_at

    def __str__(self):
        return f'{self.student.username} @ {self.course.title} [{self.status}]'


def archive_membership(enrollments) -> None:
    """O'chirilishi kerak bo'lgan TASDIQLANGAN yozuvlarning izini saqlaydi (asl birinchi qo'shilgan payt eskisi qoladi)."""
    now = timezone.now()
    for e in enrollments:
        if e.status != Enrollment.Status.APPROVED:
            continue
        history, created = EnrollmentHistory.objects.get_or_create(
            course_id=e.course_id, student_id=e.student_id, defaults={'first_joined_at': e.member_since, 'left_at': now},
        )
        if not created:
            history.left_at = now
            history.save(update_fields=['left_at', 'updated_at'])


class EnrollmentHistory(TimeStampedUUIDModel):
    """Guruhdan chiqarilgan (yoki o'zi chiqqan) o'quvchining a'zolik izi: yozuv o'chirilganda ham asl birinchi qo'shilgan payt
    va chiqqan payt saqlanadi, shunda qayta qo'shilganda davomat tarixi yo'qolmaydi."""

    course = ForeignKey('lessons.Course', CASCADE, related_name='enrollment_history')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='enrollment_history')
    first_joined_at = DateTimeField()
    left_at = DateTimeField()

    class Meta:
        constraints = [UniqueConstraint(fields=['course', 'student'], name='unique_history_course_student')]


class Lesson(TimeStampedUUIDModel, SoftDeleteModel):
    class Status(TextChoices):
        SCHEDULED = 'scheduled', 'Rejalashtirilgan'
        LIVE = 'live', 'Jonli'
        FINISHED = 'finished', 'Tugagan'
        CANCELLED = 'cancelled', 'Bekor qilingan'

    class RecordMode(TextChoices):
        ASK = 'ask', "So'raldi, tanlanmagan"
        ON = 'on', 'Yozilsin'
        OFF = 'off', 'Yozilmasin'

    course = ForeignKey('lessons.Course', CASCADE, related_name='lessons')
    # Bo'sh bo'lishi mumkin — takrorlanuvchi jadval yaratishda o'qituvchidan
    # mavzu so'ralmaydi (bitta mavzu barcha darslarga bir xil yozilib
    # ketmasligi uchun); frontend mavzusiz darsni "Mavzu yozilmagan" deb
    # belgilaydi, o'qituvchi keyin har birini alohida tahrirlab yozadi.
    title = CharField(max_length=200, blank=True)
    starts_at = DateTimeField(db_index=True)
    duration_min = PositiveIntegerField(default=45)
    status = CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED, db_index=True)
    # O'qituvchi HAQIQATDA kirgan payt (apps.live.services.issue_room_token,
    # status LIVE'ga o'tganda) — rejalashtirilgan `starts_at`dan farqli
    # (o'qituvchi kech kirishi mumkin). auto_finish_expired_lessons muddatni
    # shundan hisoblaydi, aks holda kech boshlangan dars darhol "tugagan"
    # deb topilib, hali davom etayotgan safar o'rtada uzilib qolardi.
    live_started_at = DateTimeField(null=True, blank=True)
    # Birinchi marta LIVE bo'lgan payt — HECH QACHON yangilanmaydi (`live_started_at` o'qituvchi qayta kirganda yangilanadi);
    # avto-yakunlash shu bo'yicha mutlaq chegara qo'yadi (2026-12-18)
    first_live_at = DateTimeField(null=True, blank=True)
    # «Tugashiga 10 daqiqa qoldi, davom ettirasizmi?» yuborilgan payt; uzaytirilsa tozalanadi va qayta so'raladi
    ending_warned_at = DateTimeField(null=True, blank=True)
    # O'qituvchi darsga kirgach tanlagan: yozuv tayyor bo'lganda guruhga tushsinmi (None — hali so'ralmagan/tanlanmagan)
    post_recording = BooleanField(null=True, blank=True)
    # Darsni SERVER yozsinmi — o'qituvchi tanlovi (2026-12-28), qurilmaga bog'liq emas (`apps/live/recording.py`):
    # '' — so'ralmagan (eski mijoz: yozuv o'zi boshlanadi), ask — so'raldi, javob kutilmoqda (yozilmaydi), on / off — tanlangan.
    record_mode = CharField(max_length=3, choices=RecordMode.choices, blank=True, default='', db_default='')
    # Ochiq rejim (2026-11-10, speaking club): yoqilganda barcha o'quvchilar (hozirgi va keyin kirganlar) so'rovsiz mikrofon/kamera
    # yoqa oladi; o'chirilganda ruxsatlar qaytarib olinadi. Ota-ona roziligi (consent camera) baribir amal qiladi.
    open_mic = BooleanField(default=False)
    # Kamera standart OCHIQ (2026-12-20): o'quvchi darsga kamerasi yoniq kiradi; o'qituvchi `media-mode` orqali yopa oladi.
    open_camera = BooleanField(default=True)
    # Tashkilotchi (2026-12-06): o'qituvchi jonli darsdan chiqib ketayotib boshqarishni o'quvchiga topshirsa — shu o'quvchi
    # xonada o'qituvchi huquqlariga ega (mikrofon/kamera/ekran ruxsatlari, ovozsiz qilish, chetlatish, doska). O'qituvchi
    # qaytib "qaytarib olish"ni tasdiqlasa yoki dars tugasa bo'shaydi. Darsni yakunlash baribir faqat o'qituvchida.
    host_delegate = ForeignKey(settings.AUTH_USER_MODEL, SET_NULL, null=True, blank=True, related_name='+')
    # O'qituvchining dars haqidagi izohi (mavzu `title`dan alohida)
    note = TextField(blank=True, default='')
    # Takrorlanuvchi dars: `{freq: 'weekly', weeks: 8, weekdays: [0, 2]}` (hafta kunlari 0=dushanba … 6=yakshanba) va
    # bitta seriyadagi hamma darsni bog'laydigan `recurrence_id`
    recurrence = JSONField(null=True, blank=True)
    recurrence_id = UUIDField(null=True, blank=True, db_index=True)
    # LiveKit room name — unique per lesson, generated once.
    room_name = CharField(max_length=64, unique=True, editable=False)

    class Meta:
        ordering = ['starts_at']

    def save(self, *args, **kwargs):
        if not self.room_name:
            self.room_name = f'lesson-{uuid.uuid4().hex[:12]}'
        super().save(*args, **kwargs)

    @property
    def began_at(self):
        """Dars haqiqatda boshlangan payt: kechikish, kelmaganlik va davomat hisobi SHUNDAN. `live_started_at` emas, chunki u
        o'qituvchi jonli darsga har qayta kirganda yangilanadi. Bazadagi ifodasi: `lessons/selectors.began_at_expr`."""
        return self.first_live_at or self.live_started_at or self.starts_at

    def __str__(self):
        return f'{self.title or self.course.title} ({self.starts_at:%Y-%m-%d %H:%M})'


class AttentionCheck(TimeStampedUUIDModel):
    """"Siz shu yerdamisiz?" — dars davomida server belgilagan tasodifiy vaqtlarda.

    Jadval server tomonda yaratiladi (EduTech.docx: o'quvchi vaqtini oldindan
    bila olmasligi kerak). 15 soniya ichida javob bo'lmasa o'tkazib yuborilgan
    hisoblanadi.
    """

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='attention_checks')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='attention_checks')
    due_at = DateTimeField(db_index=True)
    answered_at = DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['due_at']

    def __str__(self):
        state = 'javob berildi' if self.answered_at else 'kutilmoqda'
        return f'{self.student.username} @ {self.due_at:%H:%M:%S} [{state}]'


class FocusEvent(TimeStampedUUIDModel):
    """Anti-cheat jurnali: o'quvchi dars oynasidan chiqib-kirishlari.

    Brauzer screenshot/screenrecord'ni taqiqlay olmaydi — lekin har bir
    chiqib-kirish shu yerga yoziladi va hisobotda ko'rinadi.
    """

    class Kind(TextChoices):
        EXIT = 'exit', 'Oynadan chiqdi'
        RETURN = 'return', 'Qaytib keldi'

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='focus_events')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='focus_events')
    kind = CharField(max_length=8, choices=Kind.choices)

    class Meta:
        ordering = ['created_at']
        # "o'quvchining oxirgi hodisasi" (away_students) va fokus hisobotlari shu bo'yicha qidiradi
        indexes = [Index(fields=['lesson', 'student', 'created_at'], name='focus_lesson_student_time')]

    def __str__(self):
        return f'{self.student.username} · {self.kind} · {self.created_at:%H:%M:%S}'


class FocusAlert(TimeStampedUUIDModel):
    """O'quvchi darsdan belgilangan martadan ko'p chiqqanda (kuzatuvchi tanlagan `ParentChildLink.focus_alert_after`,
    kuzatuvchi bo'lmasa FOCUS_PARENT_ALERT_THRESHOLD) bir marta yaratiladi — ota-ona paneliga ko'rinadigan signal (EPAM imtihon uslubi:
    1-2 marta ogohlantirish, uchinchisida ota-onaga xabar boradi).
    """

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='focus_alerts')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='focus_alerts')
    exit_count = PositiveIntegerField()
    notified_parents = JSONField(default=list, blank=True)  # shu dars bo'yicha xabar olgan kuzatuvchilar (har biriga bir marta)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            UniqueConstraint(fields=['lesson', 'student'], name='unique_lesson_student_focus_alert'),
        ]

    def __str__(self):
        return f'{self.student.username} @ {(self.lesson.title or self.lesson.course.title)} · {self.exit_count} marta chiqdi'


class LessonRecording(TimeStampedUUIDModel):
    """Dars video yozuvi (EduTech.docx: "video zapis avtomatik saqlansin").

    Ikki qismdan yig'iladi:
      - VIDEO: LiveKit Track Egress o'qituvchi kamerasini xom (qayta
        kodlashsiz) nusxa ko'chiradi -> `video_file_name`.
      - AUDIO: o'qituvchi brauzeri barcha ishtirokchilar ovozini ichkarida
        aralashtirib (Web Audio API), bo'lak-bo'lak (chunk) serverga
        yuklaydi -> `audio_file_name` (server tomonda qo'shib boriladi).
    Ikkalasi ham tayyor bo'lgach (`video_ready_at` va `audio_finalized_at`
    ikkalasi bor), fon jarayonida `ffmpeg`da vaqt farqiga moslab (`-itsoffset`,
    `video_started_at`/`audio_started_at` orqali hisoblanadi) bitta faylga
    birlashtiriladi -> yakuniy `file_name`. Fayl `recordings` volume'ida
    turadi va FAQAT auth endpoint orqali beriladi. O'qituvchi guruhni
    (kursni) o'chirmaguncha saqlanadi.
    """

    class Status(TextChoices):
        PENDING = 'pending', 'Boshlanmoqda'       # so'rov yuborildi, egress hali tasdiqlamadi
        RECORDING = 'recording', 'Yozilmoqda'     # egress tasdiqladi (egress_id bor)
        MERGING = 'merging', 'Birlashtirilmoqda'  # video+audio tayyor, ffmpeg ishlamoqda
        COMPLETED = 'completed', 'Tayyor'
        FAILED = 'failed', 'Xatolik'

    lesson = OneToOneField('lessons.Lesson', CASCADE, related_name='recording')
    # O'qituvchi dars tugatishda beradigan nom — chatga shu nom bilan tushadi
    title = CharField(max_length=200, blank=True)
    egress_id = CharField(max_length=64, blank=True)
    # Server tomonda yozish (LiveKit Egress, `apps/live/egress.py`, 2026-12-24): har boshlangan qism
    # `{"id", "file", "started_at"}`. Xona qayta ochilsa yangi qism qo'shiladi; dars tugagach qismlar bitta `file_name` ga ulanadi.
    # NULL ruxsat — eski kod (yangilanish paytida ikkinchi server) yozuv yaratganda ustun bo'sh qoladi.
    egress_files = JSONField(default=list, blank=True, null=True)
    egress_done_at = DateTimeField(null=True, blank=True)  # Egress qismlari yakunlandi (fayl bilan yoki faylsiz)
    # Yakuniy (video+audio birlashtirilgan) fayl — faqat merge tugagach to'ladi
    file_name = CharField(max_length=255, blank=True)
    # iOS/Safari ochadigan nusxa (H.264 + AAC: MP4, faqat audio bo'lsa M4A). Asl WebM saqlanadi; nusxa fonda
    # tayyorlanadi (`manage.py convert_recordings`). `mp4_error`: '' (navbatda) | 'converting' | xato matni.
    mp4_file_name = CharField(max_length=255, blank=True)
    mp4_error = TextField(blank=True)
    status = CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = TextField(blank=True)
    ended_at = DateTimeField(null=True, blank=True)
    # 2026-11-10: dars tugatilganda o'qituvchi tanlaydi — yozuv tayyor bo'lgach guruh chatiga avtomatik tushsinmi (standart: ha).
    # Yozuv sahifasidagi "Chatga yuborish" (`share_recording`) bundan mustaqil: o'qituvchi keyin qo'lda yubora oladi.
    post_to_chat = BooleanField(default=True)
    # Guruhga e'lon qilingan payt (bir marta). Yangi yozuvlar MP4 nusxa tayyor bo'lgunicha hech kimga ochilmaydi va e'lon qilinmaydi
    # (`convert_required`); eski yozuvlar (maydon yo'q paytdagilar) avvalgidek WebM bilan ochiladi va qayta e'lon qilinmaydi.
    announced_at = DateTimeField(null=True, blank=True)
    convert_required = BooleanField(default=False)
    # E'lon yiqilgan payt (birinchi xato) — `recover_recordings` qayta urinadi; muvaffaqiyatda tozalanadi.
    announce_failed_at = DateTimeField(null=True, blank=True)
    # Birlashtirish to'liq bajarilmagan bo'lsa sababi (yozuv ochiladi, lekin bir qismi yetishmasligi mumkin). Bo'sh bo'lmasa
    # `prune_recordings` bu yozuvning hech bir faylini o'chirmaydi; xom fayllarni tekshirgach admin maydonni tozalaydi.
    merge_warning = TextField(blank=True, default='', db_default='')

    # ── Video (Track Egress) ──
    video_file_name = CharField(max_length=255, blank=True)
    video_started_at = DateTimeField(null=True, blank=True)
    video_ready_at = DateTimeField(null=True, blank=True)  # egress to'xtatildi

    # ── Audio (brauzer -> chunked upload) ──
    audio_file_name = CharField(max_length=255, blank=True)
    audio_started_at = DateTimeField(null=True, blank=True)  # brauzer yuborgan, birinchi chunk'da
    audio_finalized_at = DateTimeField(null=True, blank=True)  # o'qituvchi "tugadi" deb belgiladi

    # ── Bo'laklar tartibi (takror yuborishdan himoya): brauzer yozuv sessiyasi (`session`) va bo'lak raqami (`index`)
    # yuboradi; server har sessiyada keyingi kutilgan raqamni saqlaydi. Eski mijoz ularni yubormasa — oddiy qo'shish.
    audio_session = CharField(max_length=64, blank=True)
    audio_next_index = PositiveIntegerField(default=0)
    video_session = CharField(max_length=64, blank=True)
    video_next_index = PositiveIntegerField(default=0)
    # Har yozuv sessiyasi qaerda boshlangan: `[{"session", "offset" (fayldagi bayt), "started_at" (brauzer vaqti)}]`.
    # O'qituvchi ekran ulashishni o'chirib-yoqsa yoki sahifani yangilasa, yangi sessiya xom faylga ulanadi va oradagi
    # tanaffus yo'qolardi (video va ovoz siljirdi). Birlashtirishda shu ma'lumot bilan tanaffus to'ldiriladi.
    video_sessions = JSONField(default=list, blank=True)
    audio_sessions = JSONField(default=list, blank=True)
    # `recover_recordings` (cron) shu yozuvni necha marta qayta birlashtirishga urindi (cheksiz takrorlamaslik uchun)
    merge_attempts = PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{(self.lesson.title or self.lesson.course.title)} [{self.status}]'


class Attendance(TimeStampedUUIDModel):
    """Auto attendance: stamped when a participant requests a room token / leaves."""

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='attendances')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='attendances')
    joined_at = DateTimeField(null=True, blank=True)
    left_at = DateTimeField(null=True, blank=True)
    # O'qituvchining izohi (masalan "Darsda faol qatnashdi") va kechikish sababi ("Transport tufayli")
    teacher_note = TextField(blank=True, default='')
    late_reason = CharField(max_length=200, blank=True, default='')

    class Meta:
        ordering = ['-joined_at']
        constraints = [
            UniqueConstraint(fields=['lesson', 'student'], name='unique_lesson_student'),
        ]

    @property
    def minutes(self):
        if self.joined_at and self.left_at:
            return int((self.left_at - self.joined_at).total_seconds() // 60)
        return None

    def __str__(self):
        return f'{self.student.username} @ {(self.lesson.title or self.lesson.course.title)}'


class LessonBan(TimeStampedUUIDModel):
    """O'qituvchi darsdan chetlashtirgan o'quvchi — qayta room token ololmaydi
    (apps.live.services.issue_room_token shu jadvalni tekshiradi)."""

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='bans')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='lesson_bans')
    banned_by = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='+')

    class Meta:
        constraints = [
            UniqueConstraint(fields=['lesson', 'student'], name='unique_lesson_student_ban'),
        ]

    def __str__(self):
        return f'{self.student.username} @ {(self.lesson.title or self.lesson.course.title)} [banned]'


class MicRequest(TimeStampedUUIDModel):
    """O'quvchi mikrofon so'ragan ("qo'l ko'tarish"), hali javob berilmagan.

    WebSocket broadcast'dan tashqari bazada ham saqlanadi — shu sababli
    o'qituvchi so'rovdan KEYIN kirsa yoki sahifani yangilasa ham, joriy
    kutayotgan so'rovlar yo'qolib qolmaydi (apps.live.services.pending_mic_requests
    orqali qayta tiklanadi, apps.board.services.get_board() javobiga qo'shiladi).
    Ruxsat berilganda yoki rad etilganda o'chiriladi (apps.live.services.grant_mic /
    deny_mic). Bitta o'quvchi — bitta darsda bir vaqtda faqat BITTA faol so'rov
    (`unique_lesson_student_mic_request` + get_or_create — qayta so'rasa dublikat
    yaratilmaydi; so'rov hal bo'lgach — o'chirilgach — yangi so'rov yuborishi mumkin).
    """

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='mic_requests')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='mic_requests')

    class Meta:
        ordering = ['created_at']  # FIFO — birinchi so'ragan birinchi ko'rinadi
        constraints = [
            UniqueConstraint(fields=['lesson', 'student'], name='unique_lesson_student_mic_request'),
        ]

    def __str__(self):
        return f'{self.student.username} @ {(self.lesson.title or self.lesson.course.title)} [mic requested]'


class CameraRequest(TimeStampedUUIDModel):
    """O'quvchi kamera so'ragan, hali javob berilmagan — `MicRequest` bilan
    bir xil naqsh (2026-09-04: kamera ham endi ruxsat bilan ochiladi, avval
    hammaga erkin edi)."""

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='camera_requests')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='camera_requests')

    class Meta:
        ordering = ['created_at']
        constraints = [
            UniqueConstraint(fields=['lesson', 'student'], name='unique_lesson_student_camera_request'),
        ]

    def __str__(self):
        return f'{self.student.username} @ {(self.lesson.title or self.lesson.course.title)} [camera requested]'


class ScreenAccess(TimeStampedUUIDModel):
    """O'qituvchi so'ragan o'quvchi ekrani (ko'rish yoki masofadan boshqarish) va o'quvchining roziligi (2026-12-20).
    Yozuv o'chirilmaydi: kim, qachon, nimaga rozi bo'lgani saqlanadi."""

    class Status(TextChoices):
        PENDING = 'pending', 'Kutilmoqda'
        ACTIVE = 'active', 'Ochiq'
        DECLINED = 'declined', 'Rad etilgan'
        ENDED = 'ended', 'Tugagan'

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='screen_accesses')
    teacher = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='+')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='+')
    control_requested = BooleanField(default=False)
    control = BooleanField(default=False)  # o'quvchi boshqarishga ham rozi bo'lgan
    status = CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reason = CharField(max_length=20, blank=True, default='')  # nega yopildi: teacher / student / replaced / left / lesson_ended ...
    started_at = DateTimeField(null=True, blank=True)
    ended_at = DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['created_at']
        indexes = [Index(fields=['lesson', 'status'])]

    def __str__(self):
        return f'{self.student.username} @ {self.lesson_id} [{self.status}]'


class LessonReminder(TimeStampedUUIDModel):
    """'Dars N daqiqadan keyin boshlanadi' bildirishnomasi — har (dars,
    foydalanuvchi) juftligiga FAQAT BIR MARTA yuboriladi (o'qituvchi ham,
    o'quvchi ham shu jadvalda, ikkalasi ham `User.lesson_reminder_minutes`ga
    ko'ra o'z vaqtida ogohlantiriladi — apps.lessons.services.send_lesson_reminders)."""

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='reminders')
    user = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='lesson_reminders')

    class Meta:
        constraints = [
            UniqueConstraint(fields=['lesson', 'user'], name='unique_lesson_reminder_user'),
        ]

    def __str__(self):
        return f'{self.user.username} @ {(self.lesson.title or self.lesson.course.title)}'


class LessonRating(TimeStampedUUIDModel):
    """O'quvchi tugagan darsga baho beradi — o'qituvchi/kurs sifatini kuzatish uchun."""

    lesson = ForeignKey('lessons.Lesson', CASCADE, related_name='ratings')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='lesson_ratings')
    stars = PositiveIntegerField()
    description = TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            UniqueConstraint(fields=['lesson', 'student'], name='unique_lesson_student_rating'),
        ]

    def __str__(self):
        return f'{self.student.username} @ {(self.lesson.title or self.lesson.course.title)} · {self.stars}★'


class ReminderPref(TimeStampedUUIDModel):
    """Foydalanuvchining SHAXSIY eslatmasi: shu dars/imtihon boshlanishidan `minutes_before` daqiqa oldin xabar.
    Umumiy sozlama (`User.lesson_reminder_minutes`) o'rniga shu dars uchun ishlaydi; yuborilgach `sent_at` to'ladi."""

    class Kind(TextChoices):
        LESSON = 'lesson', 'Dars'
        EXAM = 'exam', 'Imtihon'

    user = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='reminder_prefs')
    kind = CharField(max_length=8, choices=Kind.choices)
    target_id = UUIDField()
    minutes_before = PositiveIntegerField(default=15)
    sent_at = DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [UniqueConstraint(fields=['user', 'kind', 'target_id'], name='unique_reminder_pref')]
        indexes = [Index(fields=['kind', 'target_id'])]


class PaymentReminderLog(TimeStampedUUIDModel):
    """Har eslatma FAQAT BIR MARTA yuboriladi: (guruh, o'quvchi, oy, necha kun oldin)."""

    course = ForeignKey('lessons.Course', CASCADE, related_name='payment_reminders')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='+')
    period = DateField()
    days_before = PositiveSmallIntegerField()
    # O'quvchiga ketdi, ota-onaga ketmadi: keyingi ishga tushishda faqat ota-onaga qayta yuboriladi
    parents_pending = BooleanField(default=False, db_default=False)

    class Meta:
        constraints = [
            UniqueConstraint(fields=['course', 'student', 'period', 'days_before'], name='unique_payment_reminder'),
        ]


class CoursePayment(TimeStampedUUIDModel):
    """Oylik to'lov belgisi: to'lov tizimi (Click/Payme) yo'q, shuning uchun o'qituvchi qaysi o'quvchi qaysi oy uchun
    to'laganini o'zi belgilaydi. `period` — oyning 1-kuni. Yozuv bor = to'lagan; yo'q = to'lamagan."""

    course = ForeignKey('lessons.Course', CASCADE, related_name='payments')
    student = ForeignKey(settings.AUTH_USER_MODEL, CASCADE, related_name='course_payments')
    period = DateField()
    amount = PositiveIntegerField(null=True, blank=True)  # so'mda; berilmasa kursning oylik narxi ko'rsatiladi
    paid_at = DateTimeField()
    note = CharField(max_length=200, blank=True, default='')
    recorded_by = ForeignKey(settings.AUTH_USER_MODEL, SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['-period']
        constraints = [UniqueConstraint(fields=['course', 'student', 'period'], name='unique_course_student_period')]

    def __str__(self):
        return f'{self.student.username} @ {self.course.title} · {self.period:%Y-%m}'
