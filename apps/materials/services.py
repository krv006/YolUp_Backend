import mimetypes
import re
from pathlib import Path

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import ParentChildLink, User
from apps.core.limits import limited_text
from apps.core.text import clean_text
from apps.core.uploads import original_file_name
from apps.lessons import selectors as lesson_selectors
from apps.lessons.models import Course, Enrollment, Lesson

from .models import Material

MAX_SIZE_MB = 50
KINDS = {
    'pdf': {'.pdf'},
    'doc': {'.doc', '.docx', '.ppt', '.pptx', '.xls', '.xlsx', '.txt', '.odt', '.csv'},
    'audio': {'.mp3', '.m4a', '.wav', '.ogg'},
    'video': {'.mp4', '.mov', '.webm'},
    'image': {'.png', '.jpg', '.jpeg', '.webp'},
    'other': {'.zip'},
}
ALLOWED = set().union(*KINDS.values())
MONTH_NAMES = (
    _('Yanvar'), _('Fevral'), _('Mart'), _('Aprel'), _('May'), _('Iyun'),
    _('Iyul'), _('Avgust'), _('Sentabr'), _('Oktabr'), _('Noyabr'), _('Dekabr'),
)


def kind_of(name: str) -> str:
    ext = Path(name or '').suffix.lower()
    return next((kind for kind, exts in KINDS.items() if ext in exts), 'other')


def can_view(user: User, course: Course) -> bool:
    """O'qituvchi (egasi), tasdiqlangan o'quvchi, o'quvchisi shu kursda bo'lgan tasdiqlangan ota-ona, admin."""
    if user.role in (User.Role.ADMIN, User.Role.SUPER_ADMIN) or user.is_superuser or course.teacher_id == user.id:
        return True
    approved = Enrollment.Status.APPROVED
    if user.role == User.Role.STUDENT:
        return Enrollment.objects.filter(course=course, student=user, status=approved).exists()
    if user.role == User.Role.PARENT:
        return Enrollment.objects.filter(
            course=course, status=approved, student__parent_links__parent=user,
            student__parent_links__status=ParentChildLink.Status.APPROVED,
        ).exists()
    return False


def sees_general(user: User) -> bool:
    """"Umumiy" papka (darssiz fayllar va chatga yuborilgan fayllar) faqat o'qituvchiga (va adminga) ochiq: o'quvchi va ota-ona uni ko'rmaydi."""
    return user.role in (User.Role.TEACHER, User.Role.ADMIN, User.Role.SUPER_ADMIN)


def visible_courses(user: User):
    if user.role in (User.Role.ADMIN, User.Role.SUPER_ADMIN) or user.is_superuser:
        return Course.objects.all()
    if user.role == User.Role.TEACHER:
        return Course.objects.filter(teacher=user)
    approved = Enrollment.Status.APPROVED
    if user.role == User.Role.STUDENT:
        return Course.objects.filter(enrollments__student=user, enrollments__status=approved)
    return Course.objects.filter(
        enrollments__status=approved, enrollments__student__parent_links__parent=user,
        enrollments__student__parent_links__status=ParentChildLink.Status.APPROVED,
    ).distinct()


def get_course(course_id) -> Course:
    try:
        return Course.objects.get(pk=course_id)
    except (Course.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Guruh topilmadi.'))


def get_lesson(course: Course, lesson_id) -> Lesson:
    try:
        return Lesson.objects.get(pk=lesson_id, course=course, is_deleted=False)
    except (Lesson.DoesNotExist, ValueError, TypeError, DjangoValidationError):
        raise ValidationError({'lesson': _("Dars bu guruhda topilmadi.")})


def upload(*, teacher: User, course_id, file, title: str = '', lesson_id=None) -> Material:
    course = get_course(course_id)
    if course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat guruh o'qituvchisi material yuklay oladi."))
    lesson = get_lesson(course, lesson_id) if lesson_id else None
    if file is None:
        raise ValidationError({'file': _('Fayl majburiy.')})
    name = original_file_name(file.name, 'material')
    if Path(name).suffix.lower() not in ALLOWED:
        raise ValidationError({'file': _("Bu turdagi fayl qo'llab-quvvatlanmaydi. Mumkin: %(allowed)s") % {
            'allowed': ', '.join(sorted(ALLOWED))}})
    if file.size > MAX_SIZE_MB * 1024 * 1024:
        raise ValidationError({'file': _('Fayl %(size).1f MB; chegara %(max)s MB.') % {'size': file.size / 1024 / 1024, 'max': MAX_SIZE_MB}})
    title = limited_text(title, 'title', 200)
    return Material.objects.create(
        course=course, lesson=lesson, uploaded_by=teacher, title=title or Path(name).stem.strip()[:200], file=file,
        original_name=name[:255], size=file.size, kind=kind_of(name),
    )


def get_material(material_id) -> Material:
    try:
        return Material.objects.select_related('course', 'uploaded_by').get(pk=material_id)
    except (Material.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Material topilmadi.'))


def delete(*, user: User, material_id) -> None:
    material = get_material(material_id)
    if material.course.teacher_id != user.id and user.role not in (User.Role.ADMIN, User.Role.SUPER_ADMIN):
        raise PermissionDenied(_("Materialni faqat guruh o'qituvchisi o'chira oladi."))
    material.file.delete(save=False)
    material.delete()


def file_for(*, user: User, material_id):
    material = get_material(material_id)
    if not can_view(user, material.course) or (material.lesson_id is None and not sees_general(user)):
        raise PermissionDenied(_("Bu materialni ko'rish huquqingiz yo'q."))
    return material.file.path, material.original_name, mimetypes.guess_type(material.original_name)[0] or 'application/octet-stream'


# ── Chatga yuborilgan fayllar ham "Umumiy" papkaga sanaladi (2026-11-25) ─────────────────────────────

def chat_files(user: User, course_ids):
    """Guruh chatiga yuborilgan HUJJAT/audio fayllari (`message_type=file`): foydalanuvchi yuborgan, o'chirilmagan. Tizim xabarlari
    (doska PDF'i — u dars papkasida alohida turadi), rasm, video va ovozli xabarlar sanalmaydi. Ota-ona guruh chatini ko'ra olmaydi,
    shuning uchun u uchun bunday fayllar ko'rsatilmaydi (ochib bo'lmaydigan fayl sanalmasin)."""
    from apps.chat.models import ChatRoom, Message, MessageAttachment

    if user.role == User.Role.PARENT:
        return MessageAttachment.objects.none()
    return MessageAttachment.objects.filter(
        message__room__kind=ChatRoom.Kind.COURSE, message__room__course_id__in=course_ids,
        message__kind=Message.Kind.USER, message__message_type=Message.Type.FILE, message__deleted_at__isnull=True,
    ).select_related('message__sender', 'message__room__course')


def chat_file_counts(user: User, course_ids) -> dict:
    return dict(
        chat_files(user, course_ids).order_by().values('message__room__course_id').annotate(n=Count('id'))
        .values_list('message__room__course_id', 'n'),
    )


def chat_file_dict(row) -> dict:
    sender = row.message.sender
    name = row.name or row.file.name.split('/')[-1]
    course = row.message.room.course
    return {
        'id': str(row.id), 'course_id': str(course.id), 'course_title': course.title, 'lesson_id': None,
        'title': Path(name).stem, 'name': name, 'size': row.size, 'kind': kind_of(name), 'mime': row.mime,
        'url': f'/api/v1/chat/attachments/{row.id}/', 'source': 'chat',
        'uploaded_by': {'id': str(sender.id), 'name': sender.get_full_name() or sender.username},
        'created_at': row.created_at,
    }


# ── Papka tuzilmasi: Guruh -> darslar -> fayllar (2026-11-10) ──────────────────────────────────────

def course_folders(user: User) -> list:
    """Guruhlar va ulardagi sonlar (Workspace -> Materiallar boshlanish ekrani):
    `file_count` (yuklangan + chatga yuborilgan fayllar + video yozuvlar + doskalar), `recording_count` (video yozuvi bor darslar), `board_count` (doskasi bo'sh emas darslar).
    Video/doska sonlari `lesson_folders` bilan bir xil qoidada: bekor qilingan/o'chirilgan darslar sanalmaydi,
    o'quvchi/ota-ona faqat tayyor yozuvni sanaydi."""
    sees_all = sees_general(user)
    uploaded = Count('materials', distinct=True) if sees_all else Count('materials', filter=Q(materials__lesson__isnull=False), distinct=True)  # "Umumiy" fayllar o'quvchiga sanalmaydi
    courses = list(visible_courses(user).annotate(file_count=uploaded).order_by('-created_at', 'title').distinct())  # yangi guruh birinchi
    ids = [c.id for c in courses]
    lessons = (
        Lesson.objects.filter(course_id__in=ids, is_deleted=False).exclude(status=Lesson.Status.CANCELLED)
        .annotate(has_recording=_recording_exists(OuterRef('pk'), sees_all), has_board=_board_exists(OuterRef('pk'), user, sees_all))
    )

    def per_course(flag: str) -> dict:
        rows = lessons.filter(**{flag: True}).values('course_id').annotate(n=Count('id')).values_list('course_id', 'n')
        return dict(rows)

    recordings, boards = per_course('has_recording'), per_course('has_board')
    in_chat = chat_file_counts(user, ids) if sees_all else {}
    return [
        {
            # `file_count` = yuklangan + chatdagi + video yozuvlar + doskalar (dars papkalaridagi `file_count` yig'indisiga teng);
            # video/doska sonlari alohida ham beriladi (`recording_count`, `board_count`)
            'id': str(c.id), 'title': c.title, 'kind': c.kind, 'subject': c.subject,
            'file_count': c.file_count + in_chat.get(c.id, 0) + recordings.get(c.id, 0) + boards.get(c.id, 0),
            'recording_count': recordings.get(c.id, 0), 'board_count': boards.get(c.id, 0),
        }
        for c in courses
    ]


# ── Kanal bo'limi: kanalga yuborilgan fayllar (2026-12-22) ──────────────────────────────────────────

def _channels(user: User):
    from apps.chat import selectors as chat_selectors
    from apps.chat.models import ChatRoom

    return chat_selectors.rooms_for(user).filter(kind=ChatRoom.Kind.CHANNEL)


def _channel_files(user: User, room_ids):
    """Kanal postlaridagi hujjat, rasm va videolar (ovozli xabarsiz); o'chirilgan va foydalanuvchi o'zidan yashirgan postlarsiz."""
    from apps.chat.models import Message, MessageAttachment

    return (
        MessageAttachment.objects.filter(
            message__room_id__in=room_ids, message__kind=Message.Kind.USER, message__deleted_at__isnull=True,
            message__thread_root__isnull=True,
        ).exclude(message__message_type=Message.Type.VOICE).exclude(message__hides__user=user)
    )


def channel_folders(user: User) -> list:
    """Foydalanuvchining kanallari (egasi, a'zo o'quvchi va kuzatuvchi) va ulardagi fayllar soni; yangi kanal birinchi."""
    rooms = list(_channels(user).order_by('-created_at'))
    counts = dict(
        _channel_files(user, [r.id for r in rooms]).order_by().values('message__room_id').annotate(n=Count('id', distinct=True))
        .values_list('message__room_id', 'n'),
    )
    return [{
        'id': str(room.id), 'title': room.title, 'kind': 'channel', 'image': room.image.url if room.image else None,
        'is_owner': room.teacher_id == user.id, 'file_count': counts.get(room.id, 0),
    } for room in rooms]


def channel_files(*, user: User, room_id, kind=None, search=None) -> tuple:
    """Bitta kanal papkasi: (kanal, fayllar qatorlari — yangisi birinchi). Fayl `url` bo'yicha chat ruxsati bilan ochiladi."""
    from apps.chat import selectors as chat_selectors
    from apps.chat.models import ChatRoom

    room = ChatRoom.objects.filter(pk=room_id, kind=ChatRoom.Kind.CHANNEL).select_related('teacher').first()
    if room is None:
        raise NotFound(_('Kanal topilmadi.'))
    if not chat_selectors.can_read(user, room):
        raise PermissionDenied(_("Bu kanal materiallarini ko'rish huquqingiz yo'q."))
    if kind and kind not in KINDS:
        raise ValidationError({'kind': _("Fayl turi noto'g'ri. Mumkin: %(kinds)s") % {'kinds': ', '.join(KINDS)}})
    needle = clean_text(search, 'search').lower()
    rows = []
    for item in _channel_files(user, [room.id]).select_related('message__sender').order_by('-message__created_at', 'order'):
        name = item.name or Path(item.file.name).name
        if (kind and kind_of(name) != kind) or needle not in name.lower():
            continue
        sender = item.message.sender
        rows.append({
            'id': str(item.id), 'channel_id': str(room.id), 'message_id': str(item.message_id), 'title': Path(name).stem, 'name': name,
            'size': item.size, 'kind': kind_of(name), 'mime': item.mime, 'url': f'/api/v1/chat/attachments/{item.id}/', 'source': 'channel',
            'can_download': chat_selectors.can_download(user, room, item.message),
            'uploaded_by': {'id': str(sender.id), 'name': sender.get_full_name() or sender.username} if sender else None,
            'created_at': item.created_at,
        })
    return room, rows


BOARD_OPEN_STATUSES = (Lesson.Status.LIVE, Lesson.Status.FINISHED)


def _owns(user: User, course: Course) -> bool:
    return course.teacher_id == user.id or user.role in (User.Role.ADMIN, User.Role.SUPER_ADMIN) or user.is_superuser


def _board_open(user: User, lesson: Lesson) -> bool:
    """O'quvchi va ota-ona doskani faqat jonli yoki tugagan darsda ko'radi, jonli darsdan chetlatilgan o'quvchi dars
    tugaguncha ko'rmaydi (`board/services.can_view` bilan bir xil qoida: materiallar boshqa eshik bo'lib qolmasin)."""
    from apps.lessons.models import LessonBan

    if _owns(user, lesson.course):
        return True
    if lesson.status == Lesson.Status.LIVE:
        return not LessonBan.objects.filter(lesson=lesson, student=user).exists()
    return lesson.status in BOARD_OPEN_STATUSES


def _board_exists(lesson_ref, user: User, is_owner: bool):
    from apps.board.models import BoardSheet

    sheets = BoardSheet.objects.filter(lesson=lesson_ref).exclude(strokes=[])
    if not is_owner:  # `_board_open` ning so'rovdagi ko'rinishi: ro'yxat va sanoq ham yopiq doskani ko'rsatmaydi
        sheets = sheets.filter(lesson__status__in=BOARD_OPEN_STATUSES).exclude(
            lesson__status=Lesson.Status.LIVE, lesson__bans__student=user,
        )
    return Exists(sheets)


def _recording_exists(lesson_ref, viewer_is_teacher: bool):
    from apps.lessons.models import LessonRecording

    qs = LessonRecording.objects.filter(lesson=lesson_ref)
    if viewer_is_teacher:  # fayli yo'q (hech narsa yozilmagan) yozuv — ochib bo'lmaydi, video sifatida sanalmaydi
        qs = qs.exclude(file_name='', mp4_file_name='', video_file_name='', audio_file_name='')
    else:  # o'quvchi/ota-ona: tayyor va MP4 kutmayotgan yozuvlar (`convert_required` va hali nusxa yo'q = yopiq)
        qs = qs.filter(status=LessonRecording.Status.COMPLETED).exclude(convert_required=True, mp4_file_name='', mp4_error__in=['', 'converting'])
    return Exists(qs)


def lesson_folders(*, user: User, course_id, month: str | None = None) -> dict:
    """Guruhdagi darslar: `file_count`, `has_recording`, `has_board` (+ darssiz fayllar "Umumiy" papkasi).
    O'quvchi/ota-ona faqat mazmuni bor (fayl, tayyor yozuv yoki doska) darslarni ko'radi; o'qituvchi hammasini (yuklash uchun)."""
    course = get_course(course_id)
    if not can_view(user, course):
        raise PermissionDenied(_("Bu guruh materiallarini ko'rish huquqingiz yo'q."))
    is_owner = _owns(user, course)
    lessons = (
        Lesson.objects.filter(course=course, is_deleted=False).exclude(status=Lesson.Status.CANCELLED)
        .annotate(
            file_count=Count('materials', distinct=True),
            has_recording=_recording_exists(OuterRef('pk'), is_owner), has_board=_board_exists(OuterRef('pk'), user, is_owner),
        )
        .order_by('starts_at')  # kurs boshidan oxirigacha: oylar ham, darslar ham (2026-12-22)
    )
    if not is_owner:
        lessons = lessons.filter(Q(file_count__gt=0) | Q(has_recording=True) | Q(has_board=True))
    lessons = list(lessons)
    numbers = lesson_selectors.lesson_numbers(course.id)  # "N-dars": mavzusiz darslar ajralib tursin
    # Oyma-oy (2026-12-18): `months` — hamma oylar xulosasi (kurs boshidan oxirigacha), `month=YYYY-MM` — faqat shu oy darslari.
    # Oy chegarasi foydalanuvchi vaqt mintaqasida (Asia/Tashkent) hisoblanadi, UTC'da emas.
    months: dict = {}
    for lesson in lessons:
        moment = timezone.localtime(lesson.starts_at)
        key = moment.strftime('%Y-%m')
        row = months.setdefault(key, {
            'month': key, 'year': moment.year, 'label': f'{MONTH_NAMES[moment.month - 1]} {moment.year}',
            'lesson_count': 0, 'video_count': 0, 'file_count': 0,
        })
        row['lesson_count'] += 1
        row['video_count'] += int(bool(lesson.has_recording))
        row['file_count'] += lesson.file_count + int(bool(lesson.has_recording)) + int(bool(lesson.has_board))
    if month:
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', month):
            raise ValidationError({'month': _("Oy 'YYYY-MM' ko'rinishida bo'lishi kerak.")})
        lessons = [lesson for lesson in lessons if timezone.localtime(lesson.starts_at).strftime('%Y-%m') == month]
    return {
        'months': list(months.values()),
        'course': {'id': str(course.id), 'title': course.title, 'kind': course.kind},
        'general': {
            # `available` — "Umumiy" papka faqat o'qituvchiga ochiq (o'quvchi/ota-onaga `false`, soni 0)
            'available': sees_general(user),
            'file_count': (
                Material.objects.filter(course=course, lesson__isnull=True).count()
                + chat_files(user, [course.id]).count()  # chatga yuborilgan fayllar ham "Umumiy" papkada
            ) if sees_general(user) else 0,
        },
        'lessons': [{
            'id': str(lesson.id), 'title': lesson.title or course.title, 'number': numbers.get(lesson.id),
            'starts_at': lesson.starts_at, 'status': lesson.status,
            # `file_count` — papkada ko'rinadigan HAMMA element: yuklangan fayllar + video yozuv + doska PDF'i (har biri 1 ta fayl).
            # Faqat yuklanganlari — `upload_count`.
            'file_count': lesson.file_count + int(bool(lesson.has_recording)) + int(bool(lesson.has_board)),
            'upload_count': lesson.file_count, 'has_recording': lesson.has_recording, 'has_board': lesson.has_board,
        } for lesson in lessons],
    }


def lesson_folder(*, user: User, lesson_id) -> dict:
    """Bitta dars papkasi: yuklangan fayllar + (tayyor bo'lsa) video yozuv va doska PDF'i alohida elementlar sifatida —
    mavjud endpointlarga havola bilan (nusxalanmaydi)."""
    try:
        lesson = Lesson.objects.select_related('course').get(pk=lesson_id, is_deleted=False)
    except (Lesson.DoesNotExist, ValueError, TypeError, DjangoValidationError):
        raise NotFound(_('Dars topilmadi.'))
    if not can_view(user, lesson.course):
        raise PermissionDenied(_("Bu dars materiallarini ko'rish huquqingiz yo'q."))
    from apps.board.models import BoardSheet
    from apps.lessons.models import LessonRecording

    is_owner = _owns(user, lesson.course)
    from apps.lessons import transcode

    recording = LessonRecording.objects.filter(lesson=lesson).first()
    if recording is not None and is_owner and not (
        recording.file_name or recording.mp4_file_name or recording.video_file_name or recording.audio_file_name
    ):
        recording = None  # fayli yo'q yozuv ro'yxatdagi sonda ham sanalmaydi (`_recording_exists`)
    if recording is not None and not is_owner and (
        recording.status != LessonRecording.Status.COMPLETED or transcode.is_converting(recording)
    ):
        recording = None
    has_board = BoardSheet.objects.filter(lesson=lesson).exclude(strokes=[]).exists() and _board_open(user, lesson)
    files = list(Material.objects.filter(lesson=lesson).select_related('course', 'uploaded_by'))
    return {
        'lesson': {
            'id': str(lesson.id), 'title': lesson.title or lesson.course.title,
            'number': lesson_selectors.lesson_numbers(lesson.course_id).get(lesson.id),
            'starts_at': lesson.starts_at, 'status': lesson.status,
        },
        'file_count': len(files) + int(recording is not None) + int(has_board),  # ro'yxatdagi `file_count` bilan bir xil qoida
        'files': files,
        'recording': {
            'status': 'converting' if transcode.is_converting(recording) else recording.status,
            'info_url': f'/api/v1/lessons/{lesson.id}/recording/',
        } if recording is not None else None,
        'board': {'pdf_url': f'/api/v1/materials/lessons/{lesson.id}/board.pdf'} if has_board else None,
    }


def board_pdf_for(*, user: User, lesson_id):
    """Doska PDF'i Materiallar orqali (ota-onada `room.token` ruxsati yo'q, shuning uchun alohida yo'l)."""
    from apps.board import services as board_services

    folder = lesson_folder(user=user, lesson_id=lesson_id)  # guruh ruxsatini tekshiradi
    lesson = Lesson.objects.select_related('course').get(pk=folder['lesson']['id'])
    if not _board_open(user, lesson):
        if lesson.status == Lesson.Status.SCHEDULED:
            raise PermissionDenied(_('Dars hali boshlanmagan.'))
        if lesson.status == Lesson.Status.CANCELLED:
            raise PermissionDenied(_('Dars bekor qilingan.'))
        raise PermissionDenied(_("Ruxsat yo'q."))
    return board_services.fresh_pdf(lesson)
