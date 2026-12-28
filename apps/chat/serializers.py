from django.db.models.manager import BaseManager
from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import UserSerializer

from . import contacts, presence, preview, selectors
from .models import ChatRoom, Message, RoomRead


def _preview_text(message: Message) -> str:
    """Xabarning qisqa matni (ro'yxat, javob va qadalgan panel uchun): matn yo'q bo'lsa fayl nomi."""
    return (message.text or message.file_name or '')[:200]


def _sender_name(user) -> str:
    return user.get_full_name() or user.username


def reply_snippet(message: Message | None):
    if message is None:
        return None
    gone = message.deleted_at is not None
    return {
        'id': str(message.id),
        'sender_name': _sender_name(message.sender),
        'text': '' if gone else _preview_text(message),
        'message_type': message.message_type,
        'is_deleted': gone,
    }


class MessageSerializer(serializers.ModelSerializer):
    """Xabar. `context`: `viewer` (kim ko'ryapti — reaksiyadagi `reacted` uchun) va `peer_read_at`
    (boshqa a'zolar eng oxirgi o'qigan vaqt — o'z xabarimdagi `status` uchun). Berilmasa (WebSocket tarqatish) —
    `status='sent'` va `reacted=false`."""

    sender = UserSerializer(read_only=True)
    file_url = serializers.SerializerMethodField()
    reply_to = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    reactions = serializers.SerializerMethodField()
    assignment = serializers.SerializerMethodField()
    forwarded_from = serializers.SerializerMethodField()
    mentions = serializers.SerializerMethodField()
    mentioned_users = serializers.SerializerMethodField()
    attachment = serializers.SerializerMethodField()
    attachments = serializers.SerializerMethodField()
    capabilities = serializers.SerializerMethodField()
    type = serializers.SerializerMethodField()
    my_submission = serializers.SerializerMethodField()
    # Kanal izohlari olib tashlangan (2026-12-22): eski ilovalar uchun kanal postida doim 0, boshqa xabarda null
    comment_count = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            'id', 'room', 'sender', 'text', 'file_url', 'created_at',
            'kind', 'system_key', 'system_params',
            'message_type', 'reply_to', 'client_message_id', 'status', 'edited_at', 'forwarded_from_name',
            'file_name', 'file_type', 'file_size', 'page_count', 'duration', 'waveform',
            'reactions', 'assignment', 'forwarded_from', 'mentions', 'mentioned_users', 'attachment', 'attachments', 'capabilities',
            'type', 'my_submission', 'thread_root', 'comment_count', 'allow_download',
        ]
        read_only_fields = ['room', 'sender', 'thread_root']

    def get_comment_count(self, obj) -> int | None:
        return 0 if obj.room.kind == ChatRoom.Kind.CHANNEL else None

    def get_file_url(self, obj) -> str | None:
        if not obj.file:
            return None
        return f'/api/v1/chat/files/{obj.id}/'

    def get_reply_to(self, obj):
        return reply_snippet(obj.reply_to)

    def get_forwarded_from(self, obj):
        """Uzatilgan xabarning asl manbasi (eski xabarlarda faqat ism bo'lishi mumkin)."""
        if not obj.forwarded_from_name and not obj.forwarded_from_message:
            return None
        author = obj.forwarded_from_author
        return {
            'message_id': str(obj.forwarded_from_message) if obj.forwarded_from_message else None,
            'author_id': str(obj.forwarded_from_author_id) if obj.forwarded_from_author_id else None,
            'author_name': (author.get_full_name() or author.username) if author else obj.forwarded_from_name,
            'room_id': str(obj.forwarded_from_room) if obj.forwarded_from_room else None,
        }

    def get_mentions(self, obj) -> list:
        return [str(user.id) for user in obj.mentions.all()]

    def get_mentioned_users(self, obj) -> list:
        return [{'id': str(user.id), 'name': _sender_name(user)} for user in obj.mentions.all()]

    def get_attachment(self, obj):
        """Biriktirilgan fayl bitta obyektda: `{type: voice|image|file, url, name, size, mime, page_count,
        duration_ms, waveform}`. `file_url`/`file_name`/... eski maydonlari ham joyida."""
        if not obj.file:
            return None
        kind = obj.message_type if obj.message_type in (Message.Type.VOICE, Message.Type.IMAGE, Message.Type.VIDEO) else 'file'
        data = {
            'type': kind, 'url': f'/api/v1/chat/files/{obj.id}/', 'name': obj.file_name, 'size': obj.file_size,
            'mime': obj.file_type, 'page_count': obj.page_count,
        }
        if kind == Message.Type.VOICE:
            data['duration_ms'] = (obj.duration or 0) * 1000
            data['waveform'] = obj.waveform or []
        return data

    def get_attachments(self, obj) -> list:
        """Hamma biriktirmalar: `[{id, type, name, mime_type, size, url, thumbnail_url, page_count, preview_url, (ovoz: duration_ms, waveform)}]`.
        `preview_url` — CSV/XLSX/TXT/DOCX uchun platforma ichida ko'rish (JSON), boshqalarda `null`.
        Eski bitta-fayl xabarlari ham shu shaklda (bitta element) chiqadi."""
        rows = list(obj.files.all())
        if not rows:
            if not obj.file:
                return []
            items = [(str(obj.id), obj.file_name or obj.file.name.split('/')[-1], obj.file_type or 'application/pdf',
                      obj.file_size, f'/api/v1/chat/files/{obj.id}/', obj.page_count)]
        else:
            items = [(str(r.id), r.name, r.mime, r.size, f'/api/v1/chat/attachments/{r.id}/', r.page_count) for r in rows]
        result = []
        for index, (ident, name, mime, size, url, pages) in enumerate(items):
            kind = (
                'image' if mime.startswith('image/') else 'video' if mime.startswith('video/')
                else 'voice' if obj.message_type == Message.Type.VOICE else 'file'
            )
            data = {
                'id': ident, 'type': kind, 'name': name, 'mime_type': mime, 'size': size, 'url': url,
                'thumbnail_url': f'{url}?thumb=1' if kind == 'image' else None, 'page_count': pages,
                'preview_url': f'{url}preview/' if kind == 'file' and preview.kind_for(mime) else None,
            }
            if kind == 'voice' and index == 0:
                data['duration_ms'] = (obj.duration or 0) * 1000
                data['waveform'] = obj.waveform or []
            result.append(data)
        return result

    def get_type(self, obj) -> str:
        """Frontend uchun yagona tur: `text|file|image|voice|homework|system`."""
        if obj.kind == Message.Kind.SYSTEM:
            return 'system'
        return 'homework' if obj.message_type == Message.Type.ASSIGNMENT else obj.message_type

    def get_my_submission(self, obj):
        """O'quvchi uchun vazifa kartasida: o'zining oxirgi topshirig'i (karta "Topshirildi · sana" ga o'tishi uchun)."""
        viewer = self.context.get('viewer')
        if obj.assignment_id is None or viewer is None or viewer.role != 'student':
            return None
        from apps.homework.models import Submission

        row = Submission.objects.filter(assignment_id=obj.assignment_id, student=viewer).order_by('-created_at').first()
        return {'id': str(row.id), 'created_at': row.created_at, 'status': row.status} if row else None

    def get_capabilities(self, obj):
        viewer = self.context.get('viewer')
        if viewer is None:
            return None
        return selectors.capabilities(viewer, self.context.get('room') or obj.room, obj)

    def get_status(self, obj) -> str:
        peer = self.context.get('peer_read_at')
        if peer is not None and obj.created_at <= peer:
            return 'read'
        delivered = self.context.get('peer_delivered_at')
        if delivered is not None and obj.created_at <= delivered:
            return 'delivered'
        return 'sent'

    def get_reactions(self, obj) -> list:
        viewer = self.context.get('viewer')
        counts: dict = {}
        mine: set = set()
        for reaction in obj.reactions.all():
            counts[reaction.emoji] = counts.get(reaction.emoji, 0) + 1
            if viewer is not None and reaction.user_id == viewer.id:
                mine.add(reaction.emoji)
        return [{'emoji': e, 'count': c, 'reacted': e in mine} for e, c in counts.items()]

    def get_assignment(self, obj):
        assignment = obj.assignment
        if assignment is None:
            return None
        from apps.homework.models import Submission
        from apps.lessons.models import Enrollment

        lesson = assignment.lesson
        members = Enrollment.objects.filter(course_id=assignment.course_id, status=Enrollment.Status.APPROVED)
        return {
            'id': str(assignment.id), 'title': assignment.title, 'description': assignment.description,
            'due_at': assignment.due_at, 'files_count': 1 if assignment.attachment else 0,
            'lesson_id': str(lesson.id) if lesson else None,
            'lesson_title': (lesson.title or lesson.course.title) if lesson else None,
            'submitted_count': Submission.objects.filter(  # guruhdan chiqqanlar sanalmaydi: son `total_count` dan oshmasin
                assignment=assignment, student__in=members.values('student'),
            ).values('student').distinct().count(),
            'total_count': members.count(),
        }


class ChatRoomRowsSerializer(serializers.ListSerializer):
    """Ro'yxat: kurs guruhlari a'zolari bitta so'rov bilan — `members_count`, `online_count` va `can_write` shundan oladi."""

    def to_representation(self, data):
        rooms = list(data.all() if isinstance(data, BaseManager) else data)
        courses = [room for room in rooms if room.kind == ChatRoom.Kind.COURSE and room.course_id]
        members = selectors.member_ids_map(courses)
        self.context.setdefault('_member_ids', {}).update(members)
        user = self.context['request'].user
        for room in courses:
            selectors.remember_membership(user, room, user.id in members[room.pk])
        return super().to_representation(rooms)


class ChatRoomSerializer(serializers.ModelSerializer):
    """Chat ro'yxati qatori — Telegram uslubidagi list uchun hamma narsa bitta joyda."""

    title = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    unread = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()
    first_unread_message_id = serializers.SerializerMethodField()
    other_user = serializers.SerializerMethodField()
    live_lesson = serializers.SerializerMethodField()
    is_pinned = serializers.SerializerMethodField()
    is_muted = serializers.SerializerMethodField()
    pinned_message = serializers.SerializerMethodField()
    pinned_messages = serializers.SerializerMethodField()
    last_read_message_id = serializers.SerializerMethodField()
    has_unread_mention = serializers.SerializerMethodField()
    online_count = serializers.SerializerMethodField()
    announcement_mode = serializers.BooleanField(source='announcement_only', read_only=True)
    can_write = serializers.SerializerMethodField()
    can_comment = serializers.SerializerMethodField()
    members_count = serializers.SerializerMethodField()
    # Kanal: bog'langan guruhlar (`course_ids`, `courses: [{id, title}]`); kurs guruhi: `course_kind` (group | club)
    course_ids = serializers.SerializerMethodField()
    courses = serializers.SerializerMethodField()
    course_kind = serializers.SerializerMethodField()
    # O'qituvchi uchun, kurs guruhi: joriy oy to'lamaganlar soni (guruh yonidagi qizil belgi); boshqalarga null
    unpaid_count = serializers.SerializerMethodField()
    overdue_count = serializers.SerializerMethodField()
    capabilities = serializers.SerializerMethodField()

    class Meta:
        list_serializer_class = ChatRoomRowsSerializer
        model = ChatRoom
        fields = [
            'id', 'kind', 'course', 'direct_status', 'image', 'announcement_only', 'announcement_mode', 'can_write', 'can_comment',
            'allow_downloads', 'capabilities', 'description', 'members_count', 'course_ids', 'courses', 'course_kind', 'unpaid_count', 'overdue_count',
            'title', 'last_message', 'unread', 'unread_count', 'first_unread_message_id',
            'other_user', 'live_lesson', 'is_pinned', 'is_muted', 'pinned_message', 'pinned_messages', 'last_read_message_id', 'has_unread_mention',
            'online_count', 'updated_at',
        ]
        read_only_fields = ['image', 'allow_downloads']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Guruh chatida o'z rasmi bo'lmasa — guruhning (kursning) rasmi ko'rinadi
        if not data.get('image') and instance.kind == ChatRoom.Kind.COURSE and instance.course_id and instance.course.avatar:
            request = self.context.get('request')
            url = instance.course.avatar.url
            data['image'] = request.build_absolute_uri(url) if request else url
        return data

    def _my_read(self, obj):
        reads = getattr(obj, 'my_reads', None)
        if reads is None:
            reads = RoomRead.objects.filter(room=obj, user=self.context['request'].user)[:1]
        return next(iter(reads), None)

    def get_live_lesson(self, obj):
        """Kurs guruhida hozir jonli (LIVE) dars bo'lsa — "qo'shilish" tugmasi
        uchun kerakli maydonlar (Telegram guruh video chat chizig'i uslubi)."""
        if obj.kind != ChatRoom.Kind.COURSE or not obj.course_id:
            return None
        from apps.lessons.models import Lesson
        live = getattr(obj.course, 'live_lessons', None)  # view'da bitta so'rov bilan oldindan yuklangan
        lesson = (live[0] if live else None) if live is not None else obj.course.lessons.filter(status=Lesson.Status.LIVE).first()
        if lesson is None:
            return None
        return {'id': str(lesson.id), 'title': lesson.title or lesson.course.title, 'room_name': lesson.room_name}

    def get_title(self, obj) -> str:
        return obj.title_for(self.context['request'].user)

    def get_other_user(self, obj):
        if obj.kind != ChatRoom.Kind.DIRECT:
            return None
        user = self.context['request'].user
        other = obj.teacher if user.id == obj.student_id else obj.student
        if other is None:
            return None
        data = UserSerializer(other).data
        # Sarlavhadagi "Hozir onlayn" / "Bugun 14:32 da faol edi" — alohida `members/` so'rovisiz
        data['is_online'] = bool(presence.online_ids([other.id]))
        data['last_seen_at'] = serializers.DateTimeField().to_representation(other.last_seen_at) if other.last_seen_at else None
        # O'qituvchi uchun: suhbatdosh ota-ona bo'lsa, uning qaysi o'quvchilarining ota-onasi
        data['children'] = self._children_of(other) if other.role == User.Role.PARENT and user.role == User.Role.TEACHER else []
        return data

    def _children_of(self, parent) -> list:
        if '_children_by_parent' not in self.context:
            self.context['_children_by_parent'] = contacts.children_by_parent(self.context['request'].user)
        return self.context['_children_by_parent'].get(parent.pk, [])

    def get_last_message(self, obj):
        # view'da prefetch qilingan bo'lsa ro'yxatdan olamiz (N+1 oldini olish)
        cached = getattr(obj, 'last_message_list', None)
        if cached is not None:
            msg = cached[0] if cached else None
        else:
            msg = obj.messages.filter(deleted_at__isnull=True, thread_root__isnull=True).order_by('-created_at').first()
        if not msg:
            return None
        data = {
            'id': str(msg.id),
            'text': _preview_text(msg)[:80],
            'message_type': msg.message_type,
            'sender': msg.sender.first_name or msg.sender.username,
            'sender_role': msg.sender.role,  # chat ro'yxatida ism yonida yorliq (O'qituvchi / O'quvchi / Ota-ona)
            'sender_id': str(msg.sender_id),  # "Siz: …" ni ism bo'yicha emas, ID bo'yicha aniqlash uchun (bir xil ismlar bo'lishi mumkin)
            'created_at': msg.created_at,
        }
        if msg.file:
            data['file_url'] = f'/api/v1/chat/files/{msg.id}/'
        return data

    def _unread_qs(self, obj):
        user = self.context['request'].user
        read = self._my_read(obj)
        qs = obj.messages.exclude(sender=user).filter(deleted_at__isnull=True, thread_root__isnull=True).exclude(hides__user=user)
        if read:
            qs = qs.filter(created_at__gt=read.last_read_at)
        return qs

    def _unread_info(self, obj) -> tuple:
        """(soni, birinchi o'qilmagan xabar id'si) — bir xona uchun bir marta hisoblanadi; xabar bo'lmasa
        ikkinchi so'rov yuborilmaydi."""
        if hasattr(obj, 'room_unread'):  # ro'yxatda selectors.with_room_stats bitta so'rovda hisoblab bergan
            return obj.room_unread, (str(obj.room_first_unread) if obj.room_first_unread else None)
        cache = self.__dict__.setdefault('_unread_cache', {})
        if obj.pk not in cache:
            qs = self._unread_qs(obj)
            count = qs.count()
            first = qs.order_by('created_at').values_list('id', flat=True).first() if count else None
            cache[obj.pk] = (count, str(first) if first else None)
        return cache[obj.pk]

    def get_unread(self, obj) -> int:
        return self._unread_info(obj)[0]

    def get_unread_count(self, obj) -> int:
        return self._unread_info(obj)[0]

    def get_first_unread_message_id(self, obj):
        return self._unread_info(obj)[1]

    def get_is_pinned(self, obj) -> bool:
        read = self._my_read(obj)
        return bool(read and read.is_pinned)

    def get_is_muted(self, obj) -> bool:
        read = self._my_read(obj)
        if not read or not read.muted:
            return False
        return read.muted_until is None or read.muted_until > timezone.now()

    def _pins(self, obj) -> list:
        from .services import pin_dict, pin_rows

        cached = getattr(obj, 'pin_list', None)
        pins = cached if cached is not None else pin_rows(obj)
        return [pin_dict(pin) for pin in pins]

    def get_pinned_messages(self, obj) -> list:
        return self._pins(obj)

    def get_pinned_message(self, obj):
        """Eng oxirgi qadalgan xabar (eski mijozlar uchun; hammasi — `pinned_messages`)."""
        pins = self._pins(obj)
        return pins[0] if pins else None

    def get_last_read_message_id(self, obj):
        if hasattr(obj, 'room_last_read_id'):
            return str(obj.room_last_read_id) if obj.room_last_read_id else None
        read = self._my_read(obj)
        if read is None:
            return None
        last = obj.messages.filter(
            deleted_at__isnull=True, created_at__lte=read.last_read_at,
        ).order_by('-created_at').values_list('id', flat=True).first()
        return str(last) if last else None

    def get_has_unread_mention(self, obj) -> bool:
        if hasattr(obj, 'room_has_mention'):
            return obj.room_has_mention
        return self._unread_qs(obj).filter(mentions=self.context['request'].user).exists()

    def get_can_write(self, obj) -> bool:
        return selectors.can_write(self.context['request'].user, obj)

    def get_can_comment(self, obj) -> bool:
        return False  # kanal izohlari olib tashlangan; maydon eski mijozlar uchun qoldi

    def _unpaid(self, obj):
        user = self.context['request'].user
        if obj.kind != ChatRoom.Kind.COURSE or not obj.course_id or obj.course.teacher_id != user.id:
            return None
        cache = self.context.setdefault('_unpaid_counts', {})
        if 'data' not in cache:
            from apps.lessons.payments import unpaid_counts_for_teacher

            cache['data'] = unpaid_counts_for_teacher(user)
        return cache['data'].get(obj.course_id, {'unpaid': 0, 'overdue': 0})

    def get_unpaid_count(self, obj) -> int | None:
        row = self._unpaid(obj)
        return None if row is None else row['unpaid']

    def get_overdue_count(self, obj) -> int | None:
        row = self._unpaid(obj)
        return None if row is None else row['overdue']

    def _channel_courses(self, obj):
        if obj.kind != ChatRoom.Kind.CHANNEL:
            return None
        return [link.course for link in obj.course_links.select_related('course')]

    def get_courses(self, obj):
        courses = self._channel_courses(obj)
        return None if courses is None else [{'id': str(c.id), 'title': c.title} for c in courses]

    def get_course_ids(self, obj):
        courses = self._channel_courses(obj)
        return None if courses is None else [str(c.id) for c in courses]

    def get_course_kind(self, obj):
        """Kurs guruhi uchun `group` yoki `club` (frontend chat ro'yxatida club belgisi uchun alohida `/clubs/` so'ramasin)."""
        return obj.course.kind if obj.kind == ChatRoom.Kind.COURSE and obj.course_id else None

    def get_members_count(self, obj) -> int | None:
        # Kanal va kurs guruhi: o'qituvchi + a'zolar (`online_count` ham shu ro'yxatdan hisoblanadi, shuning uchun onlayn <= a'zolar)
        return len(self._member_ids(obj)) if obj.kind in (ChatRoom.Kind.CHANNEL, ChatRoom.Kind.COURSE) else None

    def _member_ids(self, obj) -> list:
        """A'zolar ro'yxati (`members_count` va `online_count` uchun bir marta); ro'yxatda hamma xonaga birdan olinadi."""
        cache = self.context.setdefault('_member_ids', {})
        if obj.pk not in cache:
            cache[obj.pk] = selectors.member_ids(obj)
        return cache[obj.pk]

    def get_capabilities(self, obj) -> dict:
        """Xona darajasidagi huquqlar: yozish, qadash va boshqalarning xabarini hamma uchun o'chirish."""
        user = self.context['request'].user
        teacher = selectors.is_room_teacher(user, obj)
        caps = {
            'write': selectors.can_write(user, obj), 'pin': selectors.can_pin(user, obj),
            'announcement': False,  # e'lon rejimi olib tashlangan; maydon eski mijozlar uchun qoldi
            'delete': teacher,
            # guruh, klub yoki kanalning o'zini butunlay o'chirish (`leave/` esa faqat ro'yxatdan yashiradi)
            'delete_room': teacher,
            'download': selectors.can_download(user, obj),
            'manage_downloads': teacher,  # "Yuklab olish" sozlamasini o'zgartira oladi
        }
        if obj.kind == ChatRoom.Kind.CHANNEL:
            caps['comment'] = False  # izohlar olib tashlangan
        return caps

    def get_online_count(self, obj) -> int:
        return len(presence.online_ids(self._member_ids(obj)))


def member_row(user, online: set, request=None) -> dict:
    """A'zolar ro'yxati qatori (guruh ma'lumotlari ekrani)."""
    avatar = None
    if user.avatar:
        avatar = request.build_absolute_uri(user.avatar.url) if request else user.avatar.url
    return {
        'id': str(user.id), 'name': _sender_name(user), 'username': user.username, 'role': user.role,
        'is_online': str(user.id) in online, 'avatar_url': avatar, 'avatar': avatar,
        'last_seen_at': user.last_seen_at,
    }
