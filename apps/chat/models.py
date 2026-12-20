"""Chat modellari — Telegram uslubi (FRD: EduTech.docx).

Qoidalar:
  - Har kurs = bitta guruh chat. Guruhni faqat o'qituvchi (kurs yaratish orqali) ochadi.
  - Direct chat FAQAT o'qituvchi ↔ o'quvchi. O'quvchilar orasida direct yo'q.
  - O'quvchi o'qituvchiga 1 martalik so'rov yuboradi; qabul qilingach chat ochiladi.
    O'qituvchi block qilsa, o'quvchi qayta so'rov yuborishi kerak.
"""
from django.db.models import (
    CASCADE,
    SET_NULL,
    BigIntegerField,
    BooleanField,
    CharField,
    DateTimeField,
    FileField,
    ForeignKey,
    ImageField,
    Index,
    JSONField,
    ManyToManyField,
    OneToOneField,
    PositiveIntegerField,
    PositiveSmallIntegerField,
    Q,
    TextChoices,
    TextField,
    UniqueConstraint,
    UUIDField,
)

from apps.core.models import TimeStampedUUIDModel
from apps.core.uploads import chat_file_path


class ChatRoom(TimeStampedUUIDModel):
    class Kind(TextChoices):
        COURSE = 'course', 'Kurs guruhi'
        DIRECT = 'direct', 'Shaxsiy'
        # Telegram kanaliga o'xshash (2026-11-10): postni faqat o'qituvchi (`teacher` = egasi) yozadi, a'zolar (`RoomMember`) o'qiydi
        # va har post ostida izoh (`Message.thread_root`) qoldiradi
        CHANNEL = 'channel', 'Kanal'

    class DirectStatus(TextChoices):
        PENDING = 'pending', "So'rov kutilmoqda"
        ACTIVE = 'active', 'Ochiq'
        BLOCKED = 'blocked', 'Bloklangan'
        # Spam/shikoyat sababli bloklangan (2026-11-10): yozib bo'lmaydi, qayta so'rov yuborib ham bo'lmaydi — faqat admin ochadi
        SPAM = 'spam', 'Spam sifatida bloklangan'

    kind = CharField(max_length=8, choices=Kind.choices, db_index=True)
    # kind=COURSE bo'lsa:
    course = OneToOneField(
        'lessons.Course', CASCADE, null=True, blank=True, related_name='chat_room',
    )
    # kind=DIRECT bo'lsa:
    teacher = ForeignKey(
        'accounts.User', CASCADE, null=True, blank=True, related_name='direct_chats_teacher',
    )
    student = ForeignKey(
        'accounts.User', CASCADE, null=True, blank=True, related_name='direct_chats_student',
    )
    direct_status = CharField(
        max_length=8, choices=DirectStatus.choices, default=DirectStatus.ACTIVE, db_index=True,
    )
    # Kim bloklagan: faqat o'sha o'qituvchi qayta ocha oladi (ikki o'qituvchi suhbatida muhim). Bo'sh (eski yozuv) — `teacher`
    blocked_by = ForeignKey('accounts.User', SET_NULL, null=True, blank=True, related_name='+')
    # O'qituvchi farzandi o'zida o'qimaydigan kuzatuvchiga o'zi yozgan (2026-12-19): kuzatuvchi ham javob yoza oladi
    teacher_opened = BooleanField(default=False)
    # kind=COURSE guruh rasmi — faqat o'qituvchi o'zgartira oladi
    image = ImageField(upload_to='group_images/', null=True, blank=True)
    # ESKIRGAN: e'lon rejimi 2026-12-19 da olib tashlandi, doim False (javobdagi maydon eski mijozlar uchun qoldi)
    announcement_only = BooleanField(default=False)
    # Guruh/kanal sozlamasi (2026-12-19): False — a'zolar fayl va rasmni faqat platforma ichida ko'radi, yuklab ololmaydi va
    # boshqa chatga uzata olmaydi. O'qituvchiga va faylni yuborgan odamning o'ziga ta'sir qilmaydi (`selectors.can_download`).
    allow_downloads = BooleanField(default=True)
    # kind=CHANNEL: nomi va tavsifi (egasi `teacher` maydonida)
    title = CharField(max_length=200, blank=True, default='')
    description = TextField(blank=True, default='')

    class Meta:
        ordering = ['-updated_at']
        constraints = [
            UniqueConstraint(
                fields=['teacher', 'student'],
                condition=Q(kind='direct'),
                name='unique_direct_teacher_student',
            ),
        ]

    def title_for(self, user) -> str:
        if self.kind == self.Kind.COURSE:
            return self.course.title
        if self.kind == self.Kind.CHANNEL:
            return self.title
        other = self.teacher if user.id == self.student_id else self.student
        return (other.get_full_name() or other.username) if other else 'Chat'

    def __str__(self):
        if self.kind == self.Kind.COURSE:
            return f'guruh: {self.course.title}'
        return f'direct: {self.teacher} ↔ {self.student} [{self.direct_status}]'


class RoomMember(TimeStampedUUIDModel):
    """Kanal a'zosi (kurs guruhida a'zolik `Enrollment` orqali, direct'da ikki tomon). `source`: a'zo kimligi — o'quvchi yoki
    shu o'quvchining tasdiqlangan ota-onasi."""

    class Source(TextChoices):
        STUDENT = 'student', "O'quvchi"
        PARENT = 'parent', 'Kuzatuvchi'

    room = ForeignKey('chat.ChatRoom', CASCADE, related_name='members')
    user = ForeignKey('accounts.User', CASCADE, related_name='room_memberships')
    source = CharField(max_length=8, choices=Source.choices, default=Source.STUDENT)
    # True — o'qituvchi shu o'quvchini (yoki uning ota-onasini) o'zi tanlab qo'shgan (`student_ids`), shuning uchun guruhdan chiqsa ham
    # kanalda qoladi. False — faqat bog'langan guruh (`ChannelCourse`) orqali kelgan: guruhdan chiqsa kanaldan ham chiqadi.
    explicit = BooleanField(default=True)

    class Meta:
        constraints = [UniqueConstraint(fields=['room', 'user'], name='unique_room_member')]

    def __str__(self):
        return f'{self.user} in {self.room_id}'


class ChannelCourse(TimeStampedUUIDModel):
    """Kanal qaysi guruhlarga bog'langan (2026-11-10): shu guruhga keyin qo'shilgan tasdiqlangan o'quvchi (va uning tasdiqlangan
    ota-onalari) kanalga AVTOMATIK a'zo bo'ladi; guruhdan chiqqan o'quvchi — chiqadi (alohida tanlanmagan bo'lsa)."""

    room = ForeignKey('chat.ChatRoom', CASCADE, related_name='course_links')
    course = ForeignKey('lessons.Course', CASCADE, related_name='channel_links')

    class Meta:
        constraints = [UniqueConstraint(fields=['room', 'course'], name='unique_channel_course')]


class SpamReport(TimeStampedUUIDModel):
    """Shaxsiy chatdagi suhbatdoshni spam/haqorat deb belgilash (barcha rollar). Belgilangach chat darhol
    `spam` holatiga o'tadi (belgilangan odam yoza olmaydi), shikoyat admin panelga tushadi."""

    class Reason(TextChoices):
        INSULT = 'insult', 'Haqorat'
        HARASSMENT = 'harassment', 'Bezovta qilish'
        ADVERTISING = 'advertising', 'Reklama'
        OTHER = 'other', 'Boshqa'

    class Status(TextChoices):
        OPEN = 'open', 'Ochiq'
        RESOLVED = 'resolved', "Tasdiqlandi (chat bloklangan qoladi)"
        DISMISSED = 'dismissed', "Rad etildi (chat qayta ochildi)"

    reporter = ForeignKey('accounts.User', CASCADE, related_name='spam_reports_made')
    reported = ForeignKey('accounts.User', CASCADE, related_name='spam_reports_received')
    room = ForeignKey('chat.ChatRoom', CASCADE, related_name='spam_reports')
    reason = CharField(max_length=16, choices=Reason.choices)
    comment = TextField(blank=True, default='')
    status = CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    # Admin chatni qayta ochganda shu holatga qaytariladi
    room_status_before = CharField(max_length=8, blank=True, default='')
    handled_by = ForeignKey('accounts.User', SET_NULL, null=True, blank=True, related_name='+')
    handled_at = DateTimeField(null=True, blank=True)
    # Shikoyat yuborilgan paytdagi suhbat parchasi [{author: 'reported'|'reporter', text, at}] — xabarlar keyin o'chirilsa ham dalil qoladi
    evidence = JSONField(default=list, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.reporter} -> {self.reported} [{self.reason}/{self.status}]'


class Message(TimeStampedUUIDModel):
    class Kind(TextChoices):
        USER = 'user', 'Foydalanuvchi'
        SYSTEM = 'system', 'Tizim'

    room = ForeignKey('chat.ChatRoom', CASCADE, related_name='messages')
    sender = ForeignKey('accounts.User', CASCADE, related_name='chat_messages')
    text = TextField()
    file = FileField(upload_to=chat_file_path, blank=True)
    # Tizim tomonidan avtomatik yoziladigan xabarlar (masalan "video yozuvi
    # tayyor") uchun: `text` hamon bitta (hozircha o'zbekcha) render sifatida
    # to'ldiriladi (eski client/bildirishnoma preview'lari uchun fallback),
    # lekin `kind='system'` bo'lganda frontend `system_key`+`system_params`
    # orqali xabarni HAR BIR ko'ruvchining o'z tilida qayta render qilishi
    # mumkin — guruh chatida turli tilli o'quvchilar bo'lgani uchun bitta
    # saqlangan matn hammaga bir xil tilda ko'rinishi to'g'ri emas
    # (2026-09-06).
    kind = CharField(max_length=16, choices=Kind.choices, default=Kind.USER)
    system_key = CharField(max_length=64, blank=True, default='')
    system_params = JSONField(blank=True, default=dict)

    class Type(TextChoices):
        TEXT = 'text', 'Matn'
        FILE = 'file', 'Fayl'
        IMAGE = 'image', 'Rasm'
        VIDEO = 'video', 'Video'
        VOICE = 'voice', 'Ovozli xabar'
        ASSIGNMENT = 'assignment', 'Vazifa kartasi'

    # Ko'rinishi (kind = kim yozgan: foydalanuvchi/tizim; message_type = ichi nima)
    message_type = CharField(max_length=12, choices=Type.choices, default=Type.TEXT)
    # Javob berilgan xabar (matn ichiga yozilgan `↪` hack'i o'rniga)
    reply_to = ForeignKey('self', SET_NULL, null=True, blank=True, related_name='replies')
    # Kanal postining izohi: izoh `thread_root=post`. Oddiy xabarlar va postlarda bo'sh
    thread_root = ForeignKey('self', CASCADE, null=True, blank=True, related_name='comments')
    # Qayta yuborishda (internet uzilsa) xabar ikki marta tushmasligi uchun client UUID'si
    client_message_id = CharField(max_length=64, blank=True, default='')
    # Fayl haqida (hajm va sahifalar soni dizaynda ko'rsatiladi)
    file_name = CharField(max_length=255, blank=True, default='')
    file_type = CharField(max_length=100, blank=True, default='')
    file_size = BigIntegerField(default=0)
    page_count = PositiveIntegerField(null=True, blank=True)
    # Yuboruvchining tanlovi (2026-12-20): boshqalar faylni saqlay oladimi. `False` — faqat platforma ichida ko'riladi, uzatilmaydi
    allow_download = BooleanField(default=True, db_default=True)
    # Ovozli xabar
    duration = PositiveIntegerField(null=True, blank=True)
    waveform = JSONField(blank=True, default=list)
    # Tahrirlash / hamma uchun o'chirish / uzatish
    edited_at = DateTimeField(null=True, blank=True)
    deleted_at = DateTimeField(null=True, blank=True)
    forwarded_from_name = CharField(max_length=150, blank=True, default='')
    # Uzatilgan xabarning ASL manbasi (zanjir bo'ylab ham o'zgarmaydi): `forwarded_from` obyekti shundan yig'iladi
    forwarded_from_message = UUIDField(null=True, blank=True)
    forwarded_from_author = ForeignKey('accounts.User', SET_NULL, null=True, blank=True, related_name='+')
    forwarded_from_room = UUIDField(null=True, blank=True)
    # Xabarda @eslatilgan a'zolar (chat a'zolari bo'lishi shart); eslatilganga bildirishnoma boradi
    mentions = ManyToManyField('accounts.User', blank=True, related_name='chat_mentions')
    # Chatdagi vazifa kartasi
    assignment = ForeignKey('homework.Assignment', SET_NULL, null=True, blank=True, related_name='chat_messages')

    class Meta:
        ordering = ['created_at']
        indexes = [Index(fields=['room', 'created_at'])]
        constraints = [
            UniqueConstraint(
                fields=['room', 'sender', 'client_message_id'],
                condition=~Q(client_message_id=''),
                name='unique_message_client_id',
            ),
        ]

    def __str__(self):
        return f'{self.sender.username}: {self.text[:40]}'


class RoomRead(TimeStampedUUIDModel):
    """Har foydalanuvchining xonada oxirgi o'qigan vaqti — unread hisoblash uchun."""

    room = ForeignKey('chat.ChatRoom', CASCADE, related_name='reads')
    user = ForeignKey('accounts.User', CASCADE, related_name='chat_reads')
    last_read_at = DateTimeField()
    # Shu foydalanuvchining qurilmasi xabarlarni QABUL QILGAN oxirgi vaqt ("yetib bordi" belgisi uchun)
    last_delivered_at = DateTimeField(null=True, blank=True)
    # Foydalanuvchining shu suhbatga nisbatan shaxsiy holati (faqat o'zi ko'radi)
    is_pinned = BooleanField(default=False)
    muted = BooleanField(default=False)
    muted_until = DateTimeField(null=True, blank=True)  # muted va bu bo'sh = doim ovozsiz
    hidden_at = DateTimeField(null=True, blank=True)  # "suhbatni o'chirish": yangi xabar kelguncha ro'yxatda yo'q

    class Meta:
        constraints = [
            UniqueConstraint(fields=['room', 'user'], name='unique_room_user_read'),
        ]


class MessageHide(TimeStampedUUIDModel):
    """"Men uchun o'chirish" — xabar faqat shu foydalanuvchiga ko'rinmaydi."""

    message = ForeignKey('chat.Message', CASCADE, related_name='hides')
    user = ForeignKey('accounts.User', CASCADE, related_name='hidden_chat_messages')

    class Meta:
        constraints = [UniqueConstraint(fields=['message', 'user'], name='unique_message_hide')]


class MessageReaction(TimeStampedUUIDModel):
    message = ForeignKey('chat.Message', CASCADE, related_name='reactions')
    user = ForeignKey('accounts.User', CASCADE, related_name='chat_reactions')
    emoji = CharField(max_length=16)

    class Meta:
        constraints = [UniqueConstraint(fields=['message', 'user', 'emoji'], name='unique_message_reaction')]


class PinnedMessage(TimeStampedUUIDModel):
    """Chat tepasidagi qadalgan xabarlar (bir nechta) — hamma a'zoga ko'rinadi. `created_at` = qadalgan payt.
    Guruhda faqat o'qituvchi, direct chatda ikkala tomon qadaydi."""

    room = ForeignKey('chat.ChatRoom', CASCADE, related_name='pins')
    message = ForeignKey('chat.Message', CASCADE, related_name='pins')
    pinned_by = ForeignKey('accounts.User', SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['-created_at']
        constraints = [UniqueConstraint(fields=['room', 'message'], name='unique_room_pinned_message')]


class MessageAttachment(TimeStampedUUIDModel):
    """Xabarga biriktirilgan fayl (bitta xabarda bir nechta bo'lishi mumkin). `Message.file*` maydonlari eski mijozlar
    uchun BIRINCHI biriktirmani aks ettirishda davom etadi."""

    message = ForeignKey('chat.Message', CASCADE, related_name='files')
    file = FileField(upload_to=chat_file_path)
    name = CharField(max_length=255, blank=True, default='')
    mime = CharField(max_length=100, blank=True, default='')
    size = BigIntegerField(default=0)
    page_count = PositiveIntegerField(null=True, blank=True)
    order = PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'created_at']
