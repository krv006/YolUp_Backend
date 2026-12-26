"""Uy vazifasi service layer — vazifa berish, topshirish, o'qituvchi baholashi.

O'quvchi fayl yuklaydi -> topshiriq darhol `pending_review` holatida o'qituvchiga
tushadi -> o'qituvchi ballni o'zi qo'yib tasdiqlaydi (`review_submission`) -> shundan
keyin natija o'quvchiga ochiladi. (AI/Gemini tekshiruv olib tashlangan.)
"""
import json
import logging
import math
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import F, prefetch_related_objects
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from apps.accounts.models import ParentChildLink, User
from apps.core import audit
from apps.core.limits import MAX_NOTE, check_ahead, limited_text
from apps.core.text import clean_text, map_text, parse_moment, time_left, xml_safe
from apps.core.uploads import original_file_name
from apps.lessons.models import Course, Enrollment, Lesson

from apps.quizzes import ai_usage, llm

from . import ai_client, html_clean, images as hw_images, questions as hw_questions, rules, selectors as hw_selectors
from .models import Assignment, AssignmentFocusEvent, AssignmentImage, Submission, SubmissionFile

logger = logging.getLogger('apps')


class ServiceUnavailable(APIException):
    status_code = 503
    default_code = 'service_unavailable'
    default_detail = _('Xizmat vaqtincha mavjud emas.')

# Suiiste'moldan himoya (fayl yuklash/xotira): soatiga topshirish chegarasi
MAX_SUBMITS_PER_ASSIGNMENT_HOUR = 5
MAX_SUBMITS_PER_HOUR = 20

# Ichki AI baholash (OpenAI): bitta cron siklida ko'pi bilan shuncha topshiriq / shuncha soniya


# Vazifa fayli (o'qituvchi biriktiradi) — faqat yuklab olinadi
ATTACHMENT_EXTENSIONS = {'.pdf', '.doc', '.docx', '.png', '.jpg', '.jpeg', '.webp'}
# O'qituvchining ovozli izohi: kengaytma -> MIME (brauzer MediaRecorder `video/webm` deb yuborishi mumkin, shuning uchun kengaytmadan olamiz)
VOICE_MIME = {'.webm': 'audio/webm', '.ogg': 'audio/ogg', '.m4a': 'audio/mp4', '.mp3': 'audio/mpeg', '.wav': 'audio/wav'}
VOICE_MAX_MB = 20
VOICE_MAX_MS = 10 * 60 * 1000

# Vazifa matni (rich HTML): ruxsat etilgan teg/atribut/CSS ro'yxati va tozalash `html_clean` da (2026-11-23).
MAX_BODY_CHARS = 300_000
RECHECK_LOCK_SECONDS = 300  # AI xizmatiga yuborish shundan uzoq davom etmaydi


def sanitize_html(html: str) -> str:
    """O'qituvchi yozgan HTML'ni tozalaydi (jadval, rasm, kod, formula, rang saqlanadi; script, on* va begona
    manzillar o'chiriladi). Katta matn (masalan base64 rasm joylangan) rad etiladi."""
    html = clean_text(html, 'html')
    if len(html) > MAX_BODY_CHARS:
        raise ValidationError({'body': _("Vazifa matni juda katta. Rasmlarni matnga joylamang, ularni yuklang.")})
    return html_clean.clean_rich_html(html)


# Vazifa matniga rasm: format Pillow bo'yicha tekshiriladi (kengaytmaga ishonilmaydi)
_IMAGE_EXTENSIONS = {'PNG': 'png', 'JPEG': 'jpg', 'WEBP': 'webp', 'GIF': 'gif'}
MAX_IMAGE_MB = 5
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGES_PER_HOUR = 200


def create_assignment_image(*, teacher: User, upload) -> AssignmentImage:
    """Vazifa matniga qo'yiladigan rasmni yuklaydi; qaytgan manzil `body` HTML'iga `<img src>` bo'lib kiradi."""
    from PIL import Image  # lazy: faqat rasm yuklashda kerak

    if upload is None:
        raise ValidationError({'file': _('Rasm fayl yuboring.')})
    if upload.size > MAX_IMAGE_MB * 1024 * 1024:
        raise ValidationError({'file': _("Rasm %(max)s MB dan katta bo'lmasligi kerak.") % {'max': MAX_IMAGE_MB}})
    try:
        with Image.open(upload) as picture:
            image_format = picture.format
            width, height = picture.size
            picture.verify()
    except Exception as exc:
        raise ValidationError({'file': _("Rasmni o'qib bo'lmadi. PNG, JPG, WEBP yoki GIF yuboring.")}) from exc
    if image_format not in _IMAGE_EXTENSIONS:
        raise ValidationError({'file': _("Rasm formati qo'llab-quvvatlanmaydi. PNG, JPG, WEBP yoki GIF yuboring.")})
    if width * height > MAX_IMAGE_PIXELS:
        raise ValidationError({'file': _("Rasm o'lchami juda katta.")})
    recent = AssignmentImage.objects.filter(owner=teacher, created_at__gte=timezone.now() - timedelta(hours=1)).count()
    if recent >= MAX_IMAGES_PER_HOUR:
        raise ValidationError({'file': _("Bir soatda juda ko'p rasm yuklandi. Birozdan keyin urinib ko'ring.")})
    upload.seek(0)
    image = AssignmentImage(owner=teacher)
    image.file.save(f'image.{_IMAGE_EXTENSIONS[image_format]}', upload, save=True)
    return image


# ── yordamchilar ────────────────────────────────────────────────────────────
def _get_course(course_id) -> Course:
    try:
        return Course.objects.get(pk=course_id)
    except (Course.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Kurs topilmadi.'))


def _get_assignment(assignment_id, allow_bank: bool = False) -> Assignment:
    try:
        a = Assignment.objects.select_related('course', 'lesson').get(pk=assignment_id)
    except (Assignment.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Vazifa topilmadi.'))
    if a.course_id is None and not allow_bank:
        # Bazadagi (guruhsiz) vazifaga topshirib/baholab bo'lmaydi — faqat `assign` qilingan nusxaga
        raise NotFound(_('Vazifa topilmadi.'))
    return a


def _is_owner(a: Assignment, user: User) -> bool:
    """Vazifa egasi: guruh vazifasida — kursning o'qituvchisi; bazadagi vazifada — muallif."""
    if a.course_id:
        return a.course.teacher_id == user.id
    return a.author_id == user.id


def _in_audience(a: Assignment, student: User) -> bool:
    """O'quvchi shu vazifani ko'rishi/topshirishi mumkinmi (vazifa guruhning faqat ba'zi o'quvchilariga berilgan bo'lishi mumkin)."""
    if not a.assigned_students.exists():
        return True
    return a.assigned_students.filter(pk=student.pk).exists()


def _audience_students(a: Assignment):
    """Vazifa berilgan o'quvchilar: belgilangan bo'lsa shular, aks holda guruhdagi hamma."""
    students = _enrolled_students(a.course).distinct()
    if a.assigned_students.exists():
        students = students.filter(assigned_homework=a)
    return students


def _submitted_ids(a: Assignment) -> set:
    """Topshirib bo'lgan o'quvchilar: OXIRGI topshirig'i qabul qilingan. Qayta topshirish so'ralgan (yoki texnik xato bilan
    tugagan) o'quvchi hali topshirmagan hisoblanadi — unga eslatma boradi (`can_submit` bilan bir xil qoida)."""
    latest: dict = {}
    for student_id, status in a.submissions.order_by('created_at').values_list('student_id', 'status'):
        latest[student_id] = status
    return {student_id for student_id, status in latest.items() if status not in RESUBMITTABLE}


def _notify_students(a: Assignment, students, *, kind: str, description: str) -> int:
    """Har o'quvchiga alohida bildirishnoma: bittasidagi xato qolganlarni ham, asosiy amalni ham to'xtatmaydi.
    Qaytaradi: nechtasi yuborildi."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    delivered = 0
    for student in students:
        try:
            send_notification(
                sender=a.course.teacher, description=description, target_type=Notification.Target.USER, user_id=student.id,
                kind=kind, link_type='assignment', link_id=str(a.id),
            )
        except Exception:  # noqa: BLE001
            logger.exception('%s bildirishnomasi yuborilmadi: %s/%s', kind, a.id, student.id)
            continue
        delivered += 1
    return delivered


def _get_submission(submission_id) -> Submission:
    try:
        return Submission.objects.select_related(
            'assignment__course', 'student',
        ).get(pk=submission_id)
    except (Submission.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Topshiriq topilmadi.'))


def _is_enrolled(user: User, course: Course) -> bool:
    return Enrollment.objects.filter(
        course=course, student=user, status=Enrollment.Status.APPROVED,
    ).exists()


def _is_parent_of(parent: User, student: User) -> bool:
    return ParentChildLink.objects.filter(
        parent=parent, student=student, status=ParentChildLink.Status.APPROVED,
    ).exists()


def _ensure_visible(user: User, a: Assignment) -> None:
    """Qoralama vazifa faqat o'z o'qituvchisiga ko'rinadi; boshqalar uchun u yo'q."""
    if a.status in (Assignment.Status.DRAFT, Assignment.Status.BANK) and not _is_owner(a, user):
        raise NotFound(_('Topshiriq topilmadi.'))
    if a.course_id and not _is_owner(a, user) and not hw_selectors.for_viewer(Assignment.objects.filter(pk=a.pk), user).exists():
        raise NotFound(_('Topshiriq topilmadi.'))  # bu vazifa o'quvchiga (ota-onaning farzandiga) berilmagan


def _bool(value, default=None):
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


_GOOGLE_FORM_HOSTS = ('docs.google.com', 'forms.gle', 'forms.google.com')


def _clean_form_url(value) -> str:
    """Google Form havolasi: bo'sh (olib tashlash) yoki `https://docs.google.com/forms/...` / `https://forms.gle/...`."""
    from urllib.parse import urlparse

    url = clean_text(value, 'value')
    if not url:
        return ''
    parsed = urlparse(url)
    host = (parsed.hostname or '').lower()
    ok_path = host != 'docs.google.com' or parsed.path.startswith('/forms')
    if parsed.scheme != 'https' or host not in _GOOGLE_FORM_HOSTS or not ok_path or len(url) > 500:
        raise ValidationError({'google_form_url': _("Google Form havolasi kerak (https://docs.google.com/forms/... yoki https://forms.gle/...).")})
    return url


def _clean_status(value) -> str:
    value = str(value or Assignment.Status.ACTIVE).strip().lower()
    if value == 'published':  # ikkinchi frontend hujjatidagi nom
        value = Assignment.Status.ACTIVE
    if value not in (Assignment.Status.DRAFT, Assignment.Status.ACTIVE):  # `bank` ni faqat tizim qo'yadi
        raise ValidationError({'status': _("draft yoki active (published) bo'lishi kerak.")})
    return value


def five_from_percent(percent):
    """0-100 foiz -> 5 ballik baho (1.0-5.0, bir xonali). Foiz yo'q bo'lsa None."""
    if percent is None:
        return None
    return round(min(5.0, max(1.0, float(percent) / 20)), 1)


def _clean_grading(grading, max_score=None):
    """Baholash turi: faqat `five` (5 ballik, max_score=5) yoki `none` (bahosiz, max_score=0).
    100 ballik tizim olib tashlangan: eski mijozlar `hundred` yuborsa ham `five` bo'lib saqlanadi."""
    grading = str(grading or Assignment.Grading.FIVE).strip().lower()
    if grading == 'hundred':
        grading = Assignment.Grading.FIVE
    if grading not in (Assignment.Grading.FIVE, Assignment.Grading.NONE):
        raise ValidationError({'grading': _("five yoki none bo'lishi kerak.")})
    return grading, (5 if grading == Assignment.Grading.FIVE else 0)


def _publish(assignment: Assignment) -> None:
    """Vazifa e'lon qilinadi: o'quvchilarga bildirishnoma va (yoqilgan bo'lsa) chatga vazifa kartasi."""
    assignment.published_at = timezone.now()
    assignment.save(update_fields=['published_at'])
    _notify_new_assignment(assignment)
    if assignment.announce_in_chat and not assignment.assigned_students.exists():  # chat kartasi butun guruhga ko'rinadi
        from apps.chat.services import post_assignment_card

        post_assignment_card(assignment)  # kurs chatida vazifa kartasi


def _can_view_course(user: User, course: Course) -> bool:
    if course.teacher_id == user.id or _is_enrolled(user, course):
        return True
    # Ota-ona: bolasi shu kursga yozilgan bo'lsa ko'radi
    child_ids = ParentChildLink.objects.filter(
        parent=user, status=ParentChildLink.Status.APPROVED,
    ).values_list('student_id', flat=True)
    return Enrollment.objects.filter(
        course=course, student_id__in=child_ids, status=Enrollment.Status.APPROVED,
    ).exists()


def _file_size(field) -> int | None:
    """Fayl hajmi baytda; fayl yo'q yoki diskda topilmasa None."""
    if not field:
        return None
    try:
        return field.size
    except (OSError, ValueError):
        return None


def _clean_voice(voice, duration_ms) -> tuple:
    """Ovozli izoh: format, hajm (20 MB) va davomiylik (10 daqiqa) tekshiriladi -> (fayl, davomiylik ms, MIME)."""
    ext = Path(voice.name or '').suffix.lower()
    if ext not in VOICE_MIME:
        raise ValidationError({'voice': _("'%(ext)s' qo'llab-quvvatlanmaydi. Mumkin: %(allowed)s") % {
            'ext': ext, 'allowed': ', '.join(sorted(VOICE_MIME)),
        }})
    if voice.size > VOICE_MAX_MB * 1024 * 1024:
        raise ValidationError({'voice': _('Ovoz %(max_mb)s MB dan katta.') % {'max_mb': VOICE_MAX_MB}})
    if voice.size == 0:
        raise ValidationError({'voice': _("Ovoz fayli bo'sh.")})
    ms = None
    if duration_ms not in (None, ''):
        try:
            ms = int(float(duration_ms))
        except (TypeError, ValueError):
            raise ValidationError({'voice_duration_ms': _("Davomiylik son bo'lishi kerak (millisekund).")})
        if ms < 0:
            raise ValidationError({'voice_duration_ms': _("Davomiylik manfiy bo'lishi mumkin emas.")})
        if ms > VOICE_MAX_MS:
            raise ValidationError({'voice_duration_ms': _('Ovoz %(minutes)s daqiqadan uzun bo\'lmasin.') % {'minutes': VOICE_MAX_MS // 60000}})
    return voice, ms, VOICE_MIME[ext]


def _voice_dict(a: Assignment):
    if not a.voice:
        return None
    return {'url': f'/api/v1/homework/assignments/{a.id}/voice/', 'duration_ms': a.voice_duration_ms, 'mime': a.voice_mime}


def _assignment_dict(a: Assignment) -> dict:
    return {
        'status': a.status,
        'published': a.status == Assignment.Status.ACTIVE,
        'announce_in_chat': a.announce_in_chat,
        'allow_late': a.allow_late,
        'ai_check': a.ai_check,
        'grading': a.grading,
        'max_score': a.max_score,
        'id': str(a.id),
        'course_id': str(a.course_id) if a.course_id else None,
        'course_title': a.course.title if a.course_id else None,
        'subject': a.course.subject if a.course_id else '',
        'is_bank': a.status == Assignment.Status.BANK,
        'source_id': str(a.source_id) if a.source_id else None,
        'google_form_url': a.google_form_url,
        'title': a.title,
        'description': a.description,
        'body': a.body,
        'attachment_name': a.attachment_name,
        'attachment_size': _file_size(a.attachment),
        'has_attachment': bool(a.attachment),
        'voice': _voice_dict(a),
        'due_at': a.due_at,
        'skill_key': a.skill_key,
        'lesson_id': str(a.lesson_id) if a.lesson_id else None,
        'lesson_title': (a.lesson.title or (a.course.title if a.course_id else '')) if a.lesson_id else None,
        'lesson_starts_at': a.lesson.starts_at if a.lesson_id else None,
        'created_at': a.created_at,
    }


def _with_questions(a: Assignment, include_correct: bool) -> dict:
    """Vazifa + savollar (o'quvchi/ota-onaga to'g'ri javoblar ko'rsatilmaydi)."""
    data = _assignment_dict(a)
    questions = hw_questions.questions_payload(a, include_correct)
    data['questions'] = questions
    data['has_questions'] = bool(questions)
    data['questions_points'] = sum(q['points'] for q in questions)
    return data


def _submission_files(s: Submission) -> list:
    """Barcha fayllar (asosiysi birinchi): `[{name, size, mime, index}]` — yuklab olish: `.../submissions/<id>/file/?index=<index>`."""
    import mimetypes

    files = [{'name': s.original_name, 'size': _file_size(s.file), 'mime': mimetypes.guess_type(s.original_name)[0] or '', 'index': 0}] if s.file else []
    for i, extra in enumerate(s.extra_files.all(), start=1):
        files.append({'name': extra.original_name, 'size': extra.size, 'mime': mimetypes.guess_type(extra.original_name)[0] or '', 'index': i})
    return files


def _summary_text(summary) -> str | None:
    """AI xulosasini MATN qilib beradi: frontend `ai_summary`ni satr deb o'qiydi (`.trim()`), ichki baholovchi esa
    `{strengths, weaknesses, topics_to_review, recommendations}` obyekti yozadi — obyekt yuborilsa o'qituvchining vazifa
    sahifasi bo'sh qolardi. To'liq tuzilma `ai_result.summary`da o'zgarmay turadi."""
    if isinstance(summary, str):
        return summary.strip() or None
    if not isinstance(summary, dict):
        return None
    lines = []
    for key in ('strengths', 'weaknesses', 'topics_to_review', 'recommendations'):
        items = summary.get(key)
        for item in (items if isinstance(items, list) else [items]):
            if isinstance(item, str) and item.strip():
                lines.append(item.strip())
    return '\n'.join(lines) or None


def _submission_dict(s: Submission, include_result: bool = True, is_teacher: bool = False, for_parent: bool = False) -> dict:
    due = s.assignment.due_at
    # O'qituvchi tasdiqlamaguncha (PENDING_REVIEW) AI'ning taklif qilgan
    # ball/bahosi o'quvchi/ota-onaga ko'rsatilmaydi — faqat o'qituvchiga.
    # AI ishlayotgan paytda (CHECKING) o'quvchi uchun ham "o'qituvchi kutilmoqda" ko'rinadi.
    waiting = s.status in (Submission.Status.PENDING_REVIEW, Submission.Status.CHECKING)
    # Ota-onaga natija faqat o'qituvchi "ota-onaga ko'rsatish"ni o'chirmagan bo'lsa ko'rinadi
    hide_result = (waiting and not is_teacher) or (for_parent and not s.share_with_parent)
    shown_status = (
        Submission.Status.PENDING_REVIEW if (s.status == Submission.Status.CHECKING and not is_teacher) else s.status
    )
    data = {
        'id': str(s.id),
        'assignment_id': str(s.assignment_id),
        'student_id': str(s.student_id),
        'student_name': f'{s.student.first_name} {s.student.last_name}'.strip() or s.student.username,
        'file_name': s.original_name,
        'files': _submission_files(s),
        'comment': s.comment,
        'status': shown_status,
        'overall_score': None if hide_result else s.overall_score,
        'grade': '' if hide_result else s.grade,
        'grade_value': None if hide_result else s.grade_value,
        'grading': s.assignment.grading,
        'max_score': s.assignment.max_score,
        'share_with_parent': s.share_with_parent,
        'teacher_comment': '' if hide_result else s.teacher_comment,
        'resubmit_comment': s.resubmit_comment if s.status == Submission.Status.RESUBMIT_REQUESTED else '',
        # "Qayta topshirish" tugmasi faqat shunda yonadi: o'qituvchi qayta topshirishni so'ragan (yoki texnik xato)
        'can_resubmit': s.status in RESUBMITTABLE and not Submission.objects.filter(
            assignment_id=s.assignment_id, student_id=s.student_id, created_at__gt=s.created_at,
        ).exists(),  # undan keyin yangi topshiriq yuborilgan bo'lsa eski qator tugmani yoqmaydi
        'error': '' if for_parent else s.error,  # ichki xato matni ("AI baholay olmadi") ota-onaga ko'rsatilmaydi
        'is_late': bool(due and s.created_at and s.created_at > due),
        'created_at': s.created_at,
        'checked_at': s.checked_at,
    }
    if include_result:
        data['result'] = None if hide_result else s.result
        if s.answers.exists():
            data['answers'] = [] if hide_result else hw_questions.answers_payload(s, is_teacher)
    if is_teacher:
        # "Tasdiqlash / baho qo'yish" tugmasi shunda yonadi (`POST submissions/<id>/review/` aynan shu holatlarni qabul qiladi);
        # AI hali tekshirayotgan (`checking`) topshiriq baholanmaydi — mijoz tugmani yashirmay, sababini ko'rsatsin
        data['can_review'] = s.status in (Submission.Status.PENDING_REVIEW, Submission.Status.DONE)
        data['reviewed_at'] = s.reviewed_at
        data['reviewed_by'] = s.reviewed_by.username if s.reviewed_by_id else None
        data['ai_overall_score'] = s.ai_overall_score
        data['ai_grade_value'] = five_from_percent(s.ai_overall_score)  # AI bahosi 5 ballik shkalada (1-5)
        data['ai_grade'] = s.ai_grade
        # AI holati — "AI tekshiruv natijasi" oynasi bo'sh ("— ball, Baho yo'q") qolmasligi uchun aniq holat:
        # checking (hali tekshirilmoqda) | ready (ball bor) | unscored (AI xulosa yozdi, lekin ball qo'ymadi) | failed (baholay olmadi) |
        # none (AI ishlatilmagan)
        data['ai_state'] = (
            'checking' if s.status == Submission.Status.CHECKING
            else 'unscored' if s.ai_result and s.ai_overall_score is None
            else 'ready' if s.ai_result else 'failed' if s.error else 'none'
        )
        # AI ball qo'ymagan bo'lsa ham (masalan ish o'qilmadi/baholab bo'lmadi) uning xulosasi o'qituvchiga ko'rinsin
        data['ai_summary'] = _summary_text((s.ai_result or {}).get('summary')) if isinstance(s.ai_result, dict) else None
        data['ai_checking_since'] = s.updated_at if s.status == Submission.Status.CHECKING else None
        if include_result:
            data['ai_result'] = s.ai_result
            data['focus'] = focus_summary(assignment_id=s.assignment_id, student=s.student, until=s.created_at)
    return data


# ── vazifa (Assignment) ─────────────────────────────────────────────────────
MAX_TITLE = 200


PAST_DUE_GRACE = timedelta(minutes=1)  # mijoz soati bilan farq


def _check_publish_due(due_at) -> None:
    """Muddati o'tgan vazifa e'lon qilinmaydi (qoralamada saqlash va e'londan keyin tahrirlash mumkin)."""
    if due_at is not None and due_at < timezone.now() - PAST_DUE_GRACE:
        raise ValidationError({'due_at': _("Muddat o'tib ketgan. Kelajakdagi vaqtni tanlang.")})


def _parse_due(due_at, current=None):
    """datetime-local ('2026-08-05T14:30') yoki ISO satrni aware datetime'ga. `current` — vazifaning hozirgi muddati."""
    return check_ahead(parse_moment(due_at, 'due_at'), 'due_at', current=current)


def _resolve_lesson(*, course: Course, lesson_id) -> Lesson | None:
    """Vazifa bog'lanadigan dars — faqat shu kursning TUGAGAN darsi bo'lishi kerak."""
    if not lesson_id:
        return None
    try:
        lesson = Lesson.objects.get(pk=lesson_id, course=course)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    if lesson.status != Lesson.Status.FINISHED:
        raise ValidationError({'lesson_id': _("Faqat tugagan darsga vazifa bog'lash mumkin.")})
    return lesson


@transaction.atomic
def create_assignment(*, teacher: User, course_id, title: str, description: str = '',
                      body: str = '', due_at=None, skill_key: str = '', lesson_id=None,
                      extra_instructions: str = '', attachment=None, voice=None, voice_duration_ms=None, status='active', announce_in_chat=True,
                      allow_late=True, grading='five', max_score=None, ai_check=None, questions=None,
                      google_form_url='') -> dict:
    """`course_id` bo'sh bo'lsa — vazifa "bazaga" tushadi (faqat muallifga ko'rinadi), keyin `assign_from_bank` bilan beriladi."""
    in_bank = course_id in (None, '')
    course = None if in_bank else _get_course(course_id)
    if course is not None and course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi vazifa bera oladi."))
    if not clean_text(title, 'title'):
        raise ValidationError({'title': _('Vazifa nomi majburiy.')})
    skill_key = clean_text(skill_key, 'skill_key').lower()
    if skill_key and skill_key not in rules.SKILL_KEYS:
        raise ValidationError({
                'skill_key': _("Noto'g'ri ko'nikma: %(skills)s") % {'skills': sorted(rules.SKILL_KEYS)},
            })
    if in_bank and lesson_id:
        raise ValidationError({'lesson_id': _("Bazadagi (guruhsiz) vazifani darsga bog'lab bo'lmaydi.")})
    lesson = None if in_bank else _resolve_lesson(course=course, lesson_id=lesson_id)
    status = Assignment.Status.BANK if in_bank else _clean_status(status)
    form_url = _clean_form_url(google_form_url)
    grading, top = _clean_grading(grading, max_score)
    cleaned_questions = hw_questions.clean_questions(questions)

    attachment_name = ''
    if attachment is not None:
        ext = Path(attachment.name or '').suffix.lower()
        if ext not in ATTACHMENT_EXTENSIONS:
            raise ValidationError({'attachment': _("'%(ext)s' qo'llab-quvvatlanmaydi. Mumkin: %(allowed)s") % {
                'ext': ext, 'allowed': ', '.join(sorted(ATTACHMENT_EXTENSIONS)),
            }})
        if attachment.size > rules.MAX_FILE_SIZE_MB * 1024 * 1024:
            raise ValidationError({
                'attachment': _('Fayl %(max_mb)s MB dan katta.') % {'max_mb': rules.MAX_FILE_SIZE_MB},
            })
        attachment_name = original_file_name(attachment.name, 'vazifa')

    voice_ms = voice_mime = None
    if voice is not None:
        voice, voice_ms, voice_mime = _clean_voice(voice, voice_duration_ms)

    if status == Assignment.Status.ACTIVE:
        _check_publish_due(_parse_due(due_at))
    assignment = Assignment.objects.create(
        course=course,
        author=teacher,
        voice=voice, voice_duration_ms=voice_ms, voice_mime=voice_mime or '',
        google_form_url=form_url,
        lesson=lesson,
        title=limited_text(title, 'title', MAX_TITLE),
        description=limited_text(description, 'description'),
        body=sanitize_html(body),
        attachment=attachment,
        attachment_name=attachment_name,
        due_at=_parse_due(due_at),
        skill_key=skill_key,
        extra_instructions=limited_text(extra_instructions, 'extra_instructions'),
        status=status,
        announce_in_chat=_bool(announce_in_chat, True),
        allow_late=_bool(allow_late, True),
        ai_check=_bool(ai_check, True),
        grading=grading,
        max_score=top,
    )
    if cleaned_questions:
        hw_questions.set_questions(assignment, cleaned_questions)
    if status == Assignment.Status.ACTIVE:
        _publish(assignment)
    return _with_questions(assignment, include_correct=True)


def _enrolled_students(course: Course):
    return User.objects.filter(
        enrollments__course=course, enrollments__status=Enrollment.Status.APPROVED,
    )


def _notify_new_assignment(assignment: Assignment) -> None:
    """Vazifa berilgan zahoti kursga yozilgan hamma o'quvchiga bildirishnoma."""
    _notify_students(
        assignment, _audience_students(assignment), kind='new_assignment',
        description=lambda: _('«%(course)s»: yangi uy vazifasi — «%(title)s».') % {'course': assignment.course.title, 'title': assignment.title},
    )


def _notify_parents_due_soon(assignment: Assignment, pending_students: list, now) -> int:
    """Topshirmagan o'quvchilarning ota-onalariga "muddatga 24 soat qoldi" (`notify_homework_due` o'chirilgan bo'lsa yuborilmaydi).
    Shu muddat uchun xabari bor o'quvchi o'tkazib yuboriladi (qayta urinishda takror bormaydi).
    Qaytaradi: (yuborilgan xabarlar soni, xato bo'lmadimi)."""
    from apps.accounts.services import _display_name
    from apps.notifications import services as notification_services
    from apps.notifications.models import Notification

    count, complete = 0, True
    for student in pending_students:
        parents = list(User.objects.filter(
            child_links__student=student, child_links__status=ParentChildLink.Status.APPROVED, notify_homework_due=True,
        ).distinct())
        if not parents:
            continue
        if Notification.objects.filter(
            kind='homework_due_soon', link_id=str(assignment.pk), data__student_id=str(student.pk),
            data__due_at=assignment.due_at.isoformat(),
        ).exists():
            continue
        try:
            notification = notification_services.send_event(
                sender=assignment.course.teacher, recipients=parents, kind='homework_due_soon',
                link_type='assignment', link_id=str(assignment.pk),
                description=lambda: _('%(name)s: «%(title)s» topshirish muddatiga %(left)s qoldi.') % {'name': _display_name(student), 'title': assignment.title, 'left': time_left(assignment.due_at - now)},
                data={'student_id': str(student.pk), 'assignment_id': str(assignment.pk), 'name': _display_name(student),
                      'due_at': assignment.due_at.isoformat()},
            )
            count += 1 if notification else 0
        except Exception:  # noqa: BLE001 — bitta ota-ona xatosi qolganlarga xalaqit bermasin
            logging.getLogger('apps').exception('homework_due_soon bildirishnomasi yuborilmadi')
            complete = False
    return count, complete


def send_deadline_reminders(*, now=None) -> dict:
    """Deadline yaqinlashganda hali topshirmagan o'quvchilarga eslatma.

    Davriy chaqirish uchun mo'ljallangan (management command + tashqi cron —
    loyihada Celery yo'q). Ikki nuqta, ikkalasi ham FAQAT BIR MARTA
    yuboriladi (reminder_*_sent_at bilan belgilanadi):
      - "yarim vaqt" — vazifa berilgan (published_at) va due_at orasidagi
        oraliqning yarmi o'tganda
      - "1 soat qoldi" — due_at'dan 1 soat oldin
    Faqat hali Submission topshirmagan o'quvchilarga yuboriladi.
    """
    now = now or timezone.now()
    sent = {'halfway': 0, '1h': 0, 'parents': 0}

    from django.db.models import Q

    assignments = (
        Assignment.objects.filter(due_at__isnull=False, due_at__gt=now, status=Assignment.Status.ACTIVE, course__is_active=True)
        .filter(Q(reminder_halfway_sent_at__isnull=True) | Q(reminder_1h_sent_at__isnull=True) | Q(reminder_parents_sent_at__isnull=True))
        .select_related('course', 'course__teacher')
    )
    for a in assignments:
        given_at = a.published_at or a.created_at  # qoralama uzoq turgan bo'lishi mumkin: o'quvchi uni e'lon qilinganda ko'rgan
        if a.due_at <= given_at:
            continue  # noto'g'ri/darhol muddat — hisoblash mantiqsiz, o'tkazib yuboriladi
        submitted_ids = _submitted_ids(a)
        pending = [s for s in _audience_students(a) if s.id not in submitted_ids]
        if not pending:
            continue

        if a.reminder_parents_sent_at is None and now >= a.due_at - timedelta(hours=24):
            count, complete = _notify_parents_due_soon(a, pending, now)
            sent['parents'] += count
            if complete:  # aks holda keyingi ishga tushishda yetmaganlarga qayta uriniladi
                a.reminder_parents_sent_at = now
                a.save(update_fields=['reminder_parents_sent_at'])

        halfway_at = given_at + (a.due_at - given_at) / 2
        if a.reminder_halfway_sent_at is None and now >= halfway_at:
            description = lambda: _("«%(course)s»: «%(title)s» topshirish muddatining yarmi o'tdi.") % {'course': a.course.title, 'title': a.title}
            delivered = _notify_students(a, pending, kind='homework_reminder', description=description)
            if delivered:  # birortasiga ham yetmasa keyingi ishga tushishda qayta uriniladi
                a.reminder_halfway_sent_at = now
                a.save(update_fields=['reminder_halfway_sent_at'])
                sent['halfway'] += delivered

        if a.reminder_1h_sent_at is None and now >= a.due_at - timedelta(hours=1):
            description = lambda: _('«%(course)s»: «%(title)s» topshirish muddatiga %(left)s qoldi!') % {'course': a.course.title, 'title': a.title, 'left': time_left(a.due_at - now)}
            delivered = _notify_students(a, pending, kind='homework_reminder', description=description)
            if delivered:
                a.reminder_1h_sent_at = now
                a.save(update_fields=['reminder_1h_sent_at'])
                sent['1h'] += delivered

    return sent


@transaction.atomic
def delete_assignment(*, teacher: User, assignment_id) -> None:
    a = _get_assignment(assignment_id, allow_bank=True)
    if not _is_owner(a, teacher):
        raise PermissionDenied(_("Faqat kurs o'qituvchisi vazifani o'chira oladi."))
    # o'quvchi ishlari ham birga o'chadi: kim, nimani, nechta ish bilan o'chirgani qolsin
    audit.record(action='homework.delete', actor=teacher, target=a, meta={'title': a.title, 'submissions': a.submissions.count()})
    a.delete()


_UNSET = object()  # "maydon umuman yuborilmadi" — bo'sh qiymatdan (o'chirish) farqlash uchun


@transaction.atomic
def update_assignment(
    *, teacher: User, assignment_id, title=_UNSET, description=_UNSET, body=_UNSET,
    due_at=_UNSET, skill_key=_UNSET, lesson_id=_UNSET, extra_instructions=_UNSET,
    attachment=_UNSET, voice=_UNSET, voice_duration_ms=_UNSET, remove_voice=_UNSET, status=_UNSET, announce_in_chat=_UNSET, allow_late=_UNSET, grading=_UNSET, max_score=_UNSET,
    ai_check=_UNSET, questions=_UNSET, google_form_url=_UNSET,
) -> dict:
    """Vazifani qisman yangilaydi (PATCH) — faqat yuborilgan maydonlar
    o'zgaradi, `create_assignment` bilan bir xil validatsiya."""
    a = _get_assignment(assignment_id, allow_bank=True)
    if not _is_owner(a, teacher):
        raise PermissionDenied(_("Faqat kurs o'qituvchisi vazifani tahrirlashi mumkin."))
    a.status = Assignment.objects.select_for_update().values_list('status', flat=True).get(pk=a.pk)  # ikki marta e'lon qilinmasin
    in_bank = a.course_id is None

    fields = []
    if title is not _UNSET:
        if not clean_text(title, 'title'):
            raise ValidationError({'title': _('Vazifa nomi majburiy.')})
        a.title = limited_text(title, 'title', MAX_TITLE)
        fields.append('title')
    if description is not _UNSET:
        a.description = limited_text(description, 'description', max(MAX_NOTE, len(a.description)))
        fields.append('description')
    if body is not _UNSET:
        a.body = sanitize_html(body)
        fields.append('body')
    if due_at is not _UNSET:
        new_due = _parse_due(due_at, a.due_at)
        if new_due != a.due_at:  # muddat ko'chdi: eslatmalar yangi muddat bo'yicha qaytadan yuboriladi
            a.reminder_halfway_sent_at = a.reminder_1h_sent_at = a.reminder_parents_sent_at = None
            fields += ['reminder_halfway_sent_at', 'reminder_1h_sent_at', 'reminder_parents_sent_at']
        a.due_at = new_due
        fields.append('due_at')
    if skill_key is not _UNSET:
        skill_key = clean_text(skill_key, 'skill_key').lower()
        if skill_key and skill_key not in rules.SKILL_KEYS:
            raise ValidationError({
                'skill_key': _("Noto'g'ri ko'nikma: %(skills)s") % {'skills': sorted(rules.SKILL_KEYS)},
            })
        a.skill_key = skill_key
        fields.append('skill_key')
    if google_form_url is not _UNSET:
        a.google_form_url = _clean_form_url(google_form_url)
        fields.append('google_form_url')
    if lesson_id is not _UNSET:
        if in_bank:
            if lesson_id:
                raise ValidationError({'lesson_id': _("Bazadagi (guruhsiz) vazifani darsga bog'lab bo'lmaydi.")})
        else:
            a.lesson = _resolve_lesson(course=a.course, lesson_id=lesson_id)
            fields.append('lesson')
    if extra_instructions is not _UNSET:
        a.extra_instructions = limited_text(extra_instructions, 'extra_instructions', max(MAX_NOTE, len(a.extra_instructions)))
        fields.append('extra_instructions')
    if attachment is not _UNSET and attachment is not None:
        ext = Path(attachment.name or '').suffix.lower()
        if ext not in ATTACHMENT_EXTENSIONS:
            raise ValidationError({'attachment': _("'%(ext)s' qo'llab-quvvatlanmaydi. Mumkin: %(allowed)s") % {
                'ext': ext, 'allowed': ', '.join(sorted(ATTACHMENT_EXTENSIONS)),
            }})
        if attachment.size > rules.MAX_FILE_SIZE_MB * 1024 * 1024:
            raise ValidationError({
                'attachment': _('Fayl %(max_mb)s MB dan katta.') % {'max_mb': rules.MAX_FILE_SIZE_MB},
            })
        a.attachment = attachment
        a.attachment_name = original_file_name(attachment.name, 'vazifa')
        fields += ['attachment', 'attachment_name']
    if voice is not _UNSET and voice is not None:
        a.voice, a.voice_duration_ms, a.voice_mime = _clean_voice(voice, None if voice_duration_ms is _UNSET else voice_duration_ms)
        fields += ['voice', 'voice_duration_ms', 'voice_mime']
    elif _bool(None if remove_voice is _UNSET else remove_voice, False) and a.voice:
        a.voice, a.voice_duration_ms, a.voice_mime = None, None, ''
        fields += ['voice', 'voice_duration_ms', 'voice_mime']

    if announce_in_chat is not _UNSET:
        a.announce_in_chat = _bool(announce_in_chat, True)
        fields.append('announce_in_chat')
    if allow_late is not _UNSET:
        a.allow_late = _bool(allow_late, True)
        fields.append('allow_late')
    if ai_check is not _UNSET:
        a.ai_check = _bool(ai_check, True)
        fields.append('ai_check')
    if grading is not _UNSET or max_score is not _UNSET:
        new_grading, top = _clean_grading(a.grading if grading is _UNSET else grading, a.max_score if max_score is _UNSET else max_score)
        if (new_grading, top) != (a.grading, a.max_score):
            if a.submissions.filter(status=Submission.Status.DONE).exists():
                raise ValidationError({'grading': _("Baholangan topshiriqlar bor — baholash turini o'zgartirib bo'lmaydi.")})
            a.grading, a.max_score = new_grading, top
            fields += ['grading', 'max_score']
    if questions is not _UNSET:
        cleaned_questions = hw_questions.clean_questions(questions)
        if a.submissions.exists():
            raise ValidationError({'questions': _("Topshiriqlar bor — savollarni o'zgartirib bo'lmaydi.")})
        hw_questions.set_questions(a, cleaned_questions)
    publish_now = False
    if status is not _UNSET and not in_bank:
        new_status = _clean_status(status)
        if new_status != a.status:
            if new_status == Assignment.Status.DRAFT:
                raise ValidationError({'status': _("E'lon qilingan vazifani qoralamaga qaytarib bo'lmaydi.")})
            _check_publish_due(a.due_at)
            a.status = new_status
            fields.append('status')
            publish_now = True

    if fields:
        a.save(update_fields=fields)
    if publish_now:
        _publish(a)  # qoralama e'lon qilindi: bildirishnoma va chat kartasi endi tushadi
    return _with_questions(a, include_correct=True)


def assignment_voice(*, user: User, assignment_id) -> tuple:
    """Ovozli izoh: ruxsat vazifa fayli bilan bir xil (guruh a'zosi, ota-ona, muallif)."""
    a = _get_assignment(assignment_id, allow_bank=True)
    if a.course_id is None:
        if not _is_owner(a, user):
            raise NotFound(_('Vazifa topilmadi.'))
    elif not _can_view_course(user, a.course):
        raise PermissionDenied(_("Bu ovozni eshitish huquqingiz yo'q."))
    _ensure_visible(user, a)
    if not a.voice:
        raise NotFound(_("Bu vazifada ovozli izoh yo'q."))
    return a.voice.path, a.voice_mime or 'audio/mpeg'


def assignment_file(*, user: User, assignment_id) -> tuple:
    a = _get_assignment(assignment_id, allow_bank=True)
    if a.course_id is None:
        if not _is_owner(a, user):
            raise NotFound(_('Vazifa topilmadi.'))
    elif not _can_view_course(user, a.course):
        raise PermissionDenied(_("Bu faylni ko'rish huquqingiz yo'q."))
    _ensure_visible(user, a)
    if not a.attachment:
        raise NotFound(_("Bu vazifada biriktirilgan fayl yo'q."))
    return a.attachment.path, a.attachment_name or 'vazifa'


def _group_stats(assignment_ids, child: User) -> dict:
    """{assignment_id: {average, rank, total}} — faqat shu farzandning TASDIQLANGAN natijasi bor vazifalar uchun. O'rtacha 10 ballik
    (overall_score / 10), o'rin — ball bo'yicha (teng ballar bir xil o'rin). Boshqa o'quvchilarning ballari chiqmaydi."""
    rows = Submission.objects.filter(
        assignment_id__in=assignment_ids, status=Submission.Status.DONE, overall_score__isnull=False,
    ).order_by('assignment_id', 'student_id', '-created_at').values('assignment_id', 'student_id', 'overall_score')
    latest: dict = {}
    for row in rows:
        latest.setdefault((row['assignment_id'], row['student_id']), row['overall_score'])
    by_assignment: dict = {}
    for (assignment_id, student_id), score in latest.items():
        by_assignment.setdefault(assignment_id, {})[student_id] = score
    result = {}
    for assignment_id, scores in by_assignment.items():
        mine = scores.get(child.id)
        if mine is None:
            continue
        result[assignment_id] = {
            'average': round(sum(scores.values()) / len(scores) / 10, 1),
            'rank': 1 + sum(1 for value in scores.values() if value > mine),
            'total': len(scores),
        }
    return result


def list_child_assignments(*, parent: User, student_id, course_id=None, status=None) -> list:
    """Ota-ona: farzandning BARCHA kurslaridagi faol vazifalar + shu farzandning topshirig'i (`my_submission`) va guruh statistikasi.
    Bir necha farzand bir kursda bo'lsa ham aniq (so'rov bitta farzand bo'yicha); N+1 yo'q."""
    from apps.accounts import consent

    child = consent.approved_child(parent, student_id)
    qs = Assignment.objects.filter(
        course__enrollments__student=child, course__enrollments__status=Enrollment.Status.APPROVED, status=Assignment.Status.ACTIVE,
    ).select_related('lesson', 'course').distinct().order_by('-created_at')
    qs = hw_selectors.for_students(qs, [child.pk])  # farzandga berilmagan (faqat ba'zi o'quvchilarga) vazifalar ko'rinmaydi
    if course_id:
        qs = qs.filter(course_id=course_id)
    assignments = list(qs)
    ids = [a.id for a in assignments]
    latest: dict = {}
    for sub in Submission.objects.filter(student=child, assignment_id__in=ids).select_related('assignment', 'student').order_by('assignment_id', '-created_at'):
        latest.setdefault(sub.assignment_id, sub)
    stats = _group_stats(ids, child)
    result = []
    for a in assignments:
        item = _assignment_dict(a)
        sub = latest.get(a.id)
        item['student_id'] = str(child.id)
        item['my_submission'] = _submission_dict(sub, include_result=False, for_parent=True) if sub else None
        shown = sub is not None and sub.status == Submission.Status.DONE and sub.share_with_parent
        item['group_stats'] = stats.get(a.id) if shown else None  # natija yashirin bo'lsa guruh statistikasi ham yashirin
        result.append(item)
    return result


REMIND_CHILD_INTERVAL_SECONDS = 3600


def remind_child(*, parent: User, assignment_id, student_id, request=None) -> dict:
    """Ota-ona farzandga vazifa haqida eslatma yuboradi (bir vazifa/farzand uchun soatiga 1 marta; oshsa 429 + `retry_after`).
    Vazifa farzandning kursida bo'lishi va hali topshirilmagan bo'lishi shart. Qaytaradi: `last_reminded_at`."""
    from rest_framework.exceptions import Throttled

    from apps.accounts import consent
    from apps.accounts.services import _display_name
    from apps.notifications import services as notification_services
    from apps.notifications.models import Notification

    child = consent.approved_child(parent, student_id)
    assignment = _get_assignment(assignment_id)
    if (not _is_enrolled(child, assignment.course) or assignment.status != Assignment.Status.ACTIVE
            or not _in_audience(assignment, child)):
        raise NotFound(_('Vazifa topilmadi.'))
    if not can_submit(child, assignment):
        raise ValidationError({'detail': _("O'quvchi bu vazifani allaqachon topshirgan.")})
    previous = (
        Notification.objects.filter(
            kind='homework_reminder', sender=parent, link_type='assignment', link_id=str(assignment.pk), recipients__user=child,
        ).order_by('-created_at').first()
    )
    now = timezone.now()
    if previous is not None and (now - previous.created_at).total_seconds() < REMIND_CHILD_INTERVAL_SECONDS:
        wait = REMIND_CHILD_INTERVAL_SECONDS - (now - previous.created_at).total_seconds()
        raise Throttled(wait=wait, detail=str(_('Eslatma soatiga bir marta yuboriladi.')))
    due = (lambda: ' ' + _('Muddat: %(when)s.') % {'when': timezone.localtime(assignment.due_at).strftime('%d.%m %H:%M')}) if assignment.due_at else (lambda: '')
    notification = notification_services.send_event(
        sender=parent, recipients=[child], kind='homework_reminder', link_type='assignment', link_id=str(assignment.pk),
        description=lambda: _('%(name)s sizga "%(title)s" vazifasini eslatdi.%(due)s') % {'name': _display_name(parent), 'title': assignment.title, 'due': due()},
        data={'assignment_id': str(assignment.pk), 'parent_id': str(parent.pk), 'from_parent': True}, request=request,
    )
    return {'last_reminded_at': notification.created_at if notification else None, 'sent': notification is not None}


def list_assignments(*, user: User, course_id=None, status=None) -> list:
    """`course_id` berilsa — shu kurs vazifalari; BERILMASA — foydalanuvchi ko'ra oladigan HAMMA kurslarning vazifalari bitta
    ro'yxatda (frontend har kurs uchun alohida so'rov yubormasin), yangisi birinchi. Admin uchun bo'sh ro'yxat (avvalgidek kurs bo'yicha ham ko'rmaydi)."""
    if course_id in (None, ''):
        from apps.lessons import selectors as lesson_selectors

        if user.role not in (User.Role.TEACHER, User.Role.STUDENT, User.Role.PARENT):
            return []
        rows = []
        for course in lesson_selectors.courses_for(user).distinct():
            rows += _list_course_assignments(user=user, course=course, status=status)
        rows.sort(key=lambda item: item['created_at'], reverse=True)
        return rows
    course = _get_course(course_id)
    if not _can_view_course(user, course):
        raise PermissionDenied(_("Bu kurs vazifalarini ko'rish huquqingiz yo'q."))
    return _list_course_assignments(user=user, course=course, status=status)


def _list_course_assignments(*, user: User, course: Course, status=None) -> list:
    queryset = course.assignments.select_related('lesson').all()
    is_teacher = course.teacher_id == user.id
    if not is_teacher:
        queryset = hw_selectors.for_viewer(queryset.filter(status=Assignment.Status.ACTIVE), user)  # qoralamalar faqat o'qituvchiga
    elif status in ('draft', 'active', 'published'):
        queryset = queryset.filter(status=_clean_status(status))
    assignments = list(queryset)
    if not assignments:
        return []
    build = _teacher_rows if is_teacher else _viewer_rows
    return build(user, course, assignments)


def _teacher_rows(user: User, course: Course, assignments: list) -> list:
    """O'qituvchi ro'yxati: hamma vazifaning sanoqlari bir nechta so'rov bilan (har vazifaga 7 tadan so'rov o'rniga)."""
    prefetch_related_objects(assignments, 'assigned_students')
    enrolled = set(_enrolled_students(course).values_list('pk', flat=True))
    submitted: dict = {}
    for assignment_id, student_id, state in Submission.objects.filter(assignment__in=assignments).values_list(
            'assignment_id', 'student_id', 'status'):
        submitted.setdefault(assignment_id, []).append((student_id, state))
    waiting = (Submission.Status.PENDING_REVIEW, Submission.Status.CHECKING)
    result = []
    for a in assignments:
        item = _assignment_dict(a)
        rows = submitted.get(a.id, [])
        assigned = [student.pk for student in a.assigned_students.all()]
        audience = enrolled.intersection(assigned) if assigned else enrolled  # `_audience_students` bilan bir xil qoida
        mine = [(student_id, state) for student_id, state in rows if student_id in audience]
        item['submissions_count'] = len(rows)
        # "N / M topshirdi": M — vazifa berilgan o'quvchilar, N — shulardan topshirganlar (bitta o'quvchi ko'p marta topshirsa ham 1)
        item['students_count'] = len(audience)
        item['submitted_count'] = len({student_id for student_id, _state in mine})
        item['pending_review_count'] = len({student_id for student_id, state in mine if state in waiting})
        item['graded_count'] = len({student_id for student_id, state in mine if state == Submission.Status.DONE})
        item['student_ids'] = [str(pk) for pk in assigned] or None
        result.append(item)
    return result


def _viewer_rows(user: User, course: Course, assignments: list) -> list:
    """O'quvchi (yoki ota-ona — bolasining) oxirgi topshirig'i holati."""
    student_ids = [user.id]
    if user.role == 'parent':
        student_ids = list(ParentChildLink.objects.filter(
            parent=user, status=ParentChildLink.Status.APPROVED,
        ).values_list('student_id', flat=True))
    latest: dict = {}
    for submission in Submission.objects.filter(assignment__in=assignments, student_id__in=student_ids).select_related(
            'student').prefetch_related('extra_files'):
        latest.setdefault(submission.assignment_id, submission)  # tartib `-created_at`: birinchisi — eng so'nggisi
    result = []
    for a in assignments:
        item = _assignment_dict(a)
        last = latest.get(a.id)
        if last is not None:
            last.assignment = a
        item['my_submission'] = _submission_dict(last, include_result=False, for_parent=user.role == 'parent') if last else None
        if user.role == User.Role.STUDENT:  # topshirish tugmasi: hali topshirmagan yoki o'qituvchi qayta so'ragan
            item['can_submit'] = last is None or last.status in RESUBMITTABLE
        result.append(item)
    return result


def list_bank(*, user: User) -> list:
    """Vazifalar bazasi: o'qituvchining guruhsiz (hali berilmagan) vazifalari + nechta guruhga berilgani."""
    rows = []
    for a in Assignment.objects.filter(course__isnull=True, author=user).order_by('-created_at'):
        item = _assignment_dict(a)
        item['copies_count'] = a.copies.count()
        item['questions_count'] = a.questions.count()
        rows.append(item)
    return rows


def _copy_questions(src: Assignment, dst: Assignment) -> None:
    from .models import AssignmentQuestion

    AssignmentQuestion.objects.bulk_create([
        AssignmentQuestion(assignment=dst, order=q.order, type=q.type, text=q.text, options=q.options, correct=q.correct, points=q.points)
        for q in src.questions.all()
    ])


def _uuid_list(raw, field: str) -> list:
    import uuid

    if raw in (None, ''):
        return []
    if not isinstance(raw, (list, tuple)):
        raise ValidationError({field: _("Identifikatorlar ro'yxati kerak.")})
    try:
        return list(dict.fromkeys(str(uuid.UUID(str(i))) for i in raw))
    except ValueError:
        raise ValidationError({field: _("Noto'g'ri identifikator.")}) from None


@transaction.atomic
def assign_from_bank(*, teacher: User, assignment_id, course_ids=None, student_ids=None, due_at=None,
                     allow_late=None, announce_in_chat=None, targets=None) -> dict:
    """Bazadagi vazifani berish: har guruh uchun ALOHIDA nusxa (topshiriqlar, muddat va baholash guruh bo'yicha mustaqil bo'lsin
    deb). `course_ids` — butun guruhga; `student_ids` — faqat shu o'quvchilarga (o'quvchi o'qituvchining bitta guruhida bo'lsa guruh
    o'zi aniqlanadi, bir nechtasida bo'lsa `course_ids` bilan ko'rsating). Ikkalasi birga bo'lsa — birlashtiriladi.
    `targets: [{course_id, student_ids?}]` — har guruh uchun aniq ro'yxat (berilsa, yuqoridagi ikki maydon e'tiborga olinmaydi):
    `student_ids` yo'q/bo'sh — butun guruhga (chat kartasi bilan); bor — faqat shu guruh o'quvchilariga (bildirishnoma ham faqat ularga,
    chat kartasi yo'q). Qaytaradi: `{count, assignments: [...]}`."""
    bank = _get_assignment(assignment_id, allow_bank=True)
    if bank.status != Assignment.Status.BANK or bank.author_id != teacher.id:
        raise NotFound(_('Vazifa bazada topilmadi.'))
    if targets is not None:
        courses, plan = _plan_from_targets(teacher, targets)
    else:
        courses, plan = _plan_from_ids(teacher, course_ids, student_ids)
    due = _parse_due(due_at)
    _check_publish_due(due)
    created = []
    for cid, only in plan.items():
        course = courses.get(cid) or _get_course(cid)
        copy = Assignment.objects.create(
            course=course, author=teacher, source=bank, title=bank.title, description=bank.description, body=bank.body,
            attachment=bank.attachment.name if bank.attachment else None, attachment_name=bank.attachment_name,
            voice=bank.voice.name if bank.voice else None, voice_duration_ms=bank.voice_duration_ms, voice_mime=bank.voice_mime,
            due_at=due, skill_key=bank.skill_key, extra_instructions=bank.extra_instructions,
            status=Assignment.Status.ACTIVE,
            announce_in_chat=_bool(announce_in_chat, True) and not only,
            allow_late=_bool(allow_late, bank.allow_late), ai_check=bank.ai_check, grading=bank.grading,
            max_score=bank.max_score, google_form_url=bank.google_form_url,
        )
        _copy_questions(bank, copy)
        if only:
            copy.assigned_students.set(User.objects.filter(pk__in=only))  # `_publish` dan OLDIN: xabar faqat tanlanganlarga boradi
        _publish(copy)
        created.append(_with_questions(copy, include_correct=True))
    return {'count': len(created), 'assignments': created}


def _plan_from_targets(teacher: User, targets) -> tuple:
    """`targets: [{course_id, student_ids?}]` -> (kurslar, {course_id: None (butun guruh) | {student_id}})."""
    if not isinstance(targets, list) or not targets:
        raise ValidationError({'targets': _("Kamida bitta guruhni tanlang.")})
    errors: dict = {}
    parsed = []
    seen = set()
    for index, item in enumerate(targets):
        if not isinstance(item, dict):
            errors[str(index)] = {'non_field_errors': [_("Noto'g'ri element.")]}
            continue
        try:
            cid = _uuid_list([item.get('course_id')], 'course_id')[0] if item.get('course_id') else None
            sids = _uuid_list(item.get('student_ids'), 'student_ids')
        except ValidationError as exc:
            errors[str(index)] = exc.detail
            continue
        if cid is None:
            errors[str(index)] = {'course_id': [_("Guruh kerak.")]}
        elif cid in seen:
            errors[str(index)] = {'course_id': [_("Bu guruh ro'yxatda ikki marta.")]}
        else:
            seen.add(cid)
            parsed.append((index, cid, sids))
    if errors:
        raise ValidationError({'targets': errors})
    courses = {str(c.pk): c for c in Course.objects.filter(pk__in=[cid for _i, cid, _s in parsed])}
    if len(courses) != len(parsed):
        raise NotFound(_('Kurs topilmadi.'))
    if any(c.teacher_id != teacher.id for c in courses.values()):
        raise PermissionDenied(_("Faqat o'z guruhlaringizga vazifa bera olasiz."))
    plan: dict = {}
    for index, cid, sids in parsed:
        if not sids:
            plan[cid] = None
            continue
        in_group = {str(pk) for pk in Enrollment.objects.filter(
            course_id=cid, student_id__in=sids, status=Enrollment.Status.APPROVED).values_list('student_id', flat=True)}
        if in_group != set(sids):
            errors[str(index)] = {'student_ids': [_("Ba'zi o'quvchilar bu guruhda emas.")]}
            continue
        total = Enrollment.objects.filter(course_id=cid, status=Enrollment.Status.APPROVED).count()
        plan[cid] = None if len(in_group) == total else set(sids)  # hamma o'quvchi tanlangan = butun guruh
    if errors:
        raise ValidationError({'targets': errors})
    return courses, plan


def _plan_from_ids(teacher: User, course_ids, student_ids) -> tuple:
    """Eski shakl: `course_ids` (butun guruh) va/yoki `student_ids` (guruh o'zi aniqlanadi)."""
    course_ids = _uuid_list(course_ids, 'course_ids')
    student_ids = _uuid_list(student_ids, 'student_ids')
    if not course_ids and not student_ids:
        raise ValidationError({'course_ids': _("Guruh yoki o'quvchilarni tanlang.")})

    courses = {str(c.pk): c for c in Course.objects.filter(pk__in=course_ids)}
    if len(courses) != len(course_ids):
        raise NotFound(_('Kurs topilmadi.'))
    if any(c.teacher_id != teacher.id for c in courses.values()):
        raise PermissionDenied(_("Faqat o'z guruhlaringizga vazifa bera olasiz."))

    plan: dict = {str(cid): None for cid in course_ids}  # None = butun guruh
    if student_ids:
        students = {str(u.pk) for u in User.objects.filter(pk__in=student_ids, role=User.Role.STUDENT)}
        if students != set(student_ids):
            raise ValidationError({'student_ids': _("O'quvchi topilmadi.")})
        enrolled: dict = {}
        for row in Enrollment.objects.filter(
            student_id__in=student_ids, course__teacher=teacher, status=Enrollment.Status.APPROVED,
        ).select_related('course'):
            enrolled.setdefault(str(row.student_id), []).append(str(row.course_id))
        for sid in student_ids:
            mine = enrolled.get(sid, [])
            if not mine:
                raise ValidationError({'student_ids': _("Bu o'quvchi sizning guruhingizda emas.")})
            if any(c in plan and plan[c] is None for c in mine):
                continue  # o'quvchining guruhi allaqachon to'liq tanlangan
            target = [c for c in mine if c in plan] or mine
            if len(target) != 1:
                raise ValidationError({'student_ids': _("O'quvchi bir nechta guruhingizda — guruhni course_ids bilan ko'rsating.")})
            plan.setdefault(target[0], set())
            if plan[target[0]] is not None:
                plan[target[0]].add(sid)
    return courses, plan


def assignment_audience(*, teacher: User, assignment_id) -> dict:
    """Vazifa guruhning qaysi o'quvchilariga berilgan: `{restricted, total, assigned_count, students: [{id, name, username,
    assigned, can_submit, submitted}]}`."""
    a = _get_assignment(assignment_id)
    if not _is_owner(a, teacher):
        raise PermissionDenied(_("Faqat kurs o'qituvchisi ko'ra oladi."))
    restricted = set(a.assigned_students.values_list('pk', flat=True))
    submitted = set(a.submissions.values_list('student_id', flat=True))
    rows = []
    for student in sorted(_enrolled_students(a.course).distinct(), key=lambda u: (u.get_full_name() or u.username).lower()):
        assigned = not restricted or student.pk in restricted
        rows.append({
            'id': str(student.pk), 'name': student.get_full_name() or student.username, 'username': student.username,
            'assigned': assigned, 'can_submit': assigned, 'submitted': student.pk in submitted,
        })
    return {'restricted': bool(restricted), 'total': len(rows), 'assigned_count': sum(1 for r in rows if r['assigned']), 'students': rows}


@transaction.atomic
def set_assignment_audience(*, teacher: User, assignment_id, student_ids) -> dict:
    """Vazifani guruhning faqat ba'zi o'quvchilariga berish (bo'sh ro'yxat yoki hamma o'quvchi = cheklovsiz). Yangi qo'shilganlarga xabar."""
    a = _get_assignment(assignment_id)
    if not _is_owner(a, teacher):
        raise PermissionDenied(_("Faqat kurs o'qituvchisi o'zgartira oladi."))
    ids = set(_uuid_list(student_ids, 'student_ids'))
    enrolled = {str(u.pk): u for u in _enrolled_students(a.course).distinct()}
    if ids - set(enrolled):
        raise ValidationError({'student_ids': _("Ba'zi o'quvchilar bu guruhda emas.")})
    before = set(a.assigned_students.values_list('pk', flat=True))
    everyone_before = not before
    if not ids or ids == set(enrolled):
        a.assigned_students.clear()
        newly = [] if everyone_before else [u for u in enrolled.values() if u.pk not in before]
    else:
        a.assigned_students.set([enrolled[i] for i in ids])
        newly = [] if everyone_before else [enrolled[i] for i in ids if enrolled[i].pk not in before]
    if newly and a.status == Assignment.Status.ACTIVE:
        description = lambda: _('«%(course)s»: yangi uy vazifasi — «%(title)s».') % {'course': a.course.title, 'title': a.title}
        transaction.on_commit(lambda: _notify_students(a, newly, kind='new_assignment', description=description))
    return assignment_audience(teacher=teacher, assignment_id=assignment_id)


def get_assignment(*, user: User, assignment_id) -> dict:
    a = _get_assignment(assignment_id, allow_bank=True)
    if a.course_id is None:  # bazadagi vazifa — faqat muallif
        if not _is_owner(a, user):
            raise NotFound(_('Vazifa topilmadi.'))
        data = _with_questions(a, include_correct=True)
        copies = list(a.copies.select_related('course').order_by('-created_at'))
        data['copies_count'] = len(copies)
        data['copies'] = [{
            'id': str(c.id), 'course_id': str(c.course_id) if c.course_id else None,
            'course_title': c.course.title if c.course_id else None, 'due_at': c.due_at, 'status': c.status,
            'submissions_count': c.submissions.count(),
            'student_ids': [str(pk) for pk in c.assigned_students.values_list('pk', flat=True)] or None,
            'created_at': c.created_at,
        } for c in copies]
        return data
    if not _can_view_course(user, a.course):
        raise PermissionDenied(_("Bu vazifani ko'rish huquqingiz yo'q."))
    _ensure_visible(user, a)
    data = _with_questions(a, include_correct=a.course.teacher_id == user.id)
    if a.course.teacher_id == user.id:
        data['student_ids'] = [str(pk) for pk in a.assigned_students.values_list('pk', flat=True)] or None
        data['ai_group_summary'] = _stored_summary(a)
        subs = list(a.submissions.select_related('student', 'assignment', 'reviewed_by').prefetch_related('extra_files'))
        data['submissions'] = [
            _submission_dict(s, include_result=False, is_teacher=True) for s in subs
        ]
        # Statistika: nechta o'quvchidan nechtasi topshirdi, o'rtacha ball
        audience = set(_audience_students(a).values_list('pk', flat=True))
        latest = {s.student_id: s for s in sorted(subs, key=lambda s: s.created_at) if s.student_id in audience}  # qayta topshirgan — oxirgisi
        # AI'ning hali tasdiqlanmagan taklifi o'rtachaga kirmaydi (`get_progress_report` bilan bir xil qoida)
        scores = [s.overall_score for s in latest.values() if s.status == Submission.Status.DONE and s.overall_score is not None]
        data['stats'] = {
            'students_count': len(audience),
            'submitted_count': len(latest),  # guruhdan chiqib ketganlar sanalmaydi
            'avg_score': round(sum(scores) / len(scores), 1) if scores else None,
        }
    else:
        student_ids = [user.id]
        if user.role == 'parent':
            student_ids = list(ParentChildLink.objects.filter(
                parent=user, status=ParentChildLink.Status.APPROVED,
            ).values_list('student_id', flat=True))
        data['submissions'] = [
            _submission_dict(s, include_result=False, for_parent=user.role == 'parent')
            for s in a.submissions.filter(student_id__in=student_ids).select_related('student').prefetch_related('extra_files')
        ]
        if user.role == User.Role.STUDENT:
            data['can_submit'] = can_submit(user, a)
    return data


# ── topshirish va o'qituvchi baholashi ──────────────────────────────────────────────
MAX_SUBMISSION_FILES = 5
MAX_SUBMISSION_COMMENT = 10000  # izohga yoki javob matniga yozilgan belgilar (uzun insho/ko'p savolli javob 2000 ga sig'masdi)


RESUBMITTABLE = (Submission.Status.RESUBMIT_REQUESTED, Submission.Status.ERROR)


def can_submit(student: User, assignment: Assignment) -> bool:
    """O'quvchi bu vazifaga (yangi) topshiriq yubora oladimi: hali topshirmagan bo'lsa yoki oxirgi topshirig'ini o'qituvchi
    qayta topshirishga qaytargan (yoki u texnik xato bilan tugagan) bo'lsa. Muddat alohida tekshiriladi."""
    last = Submission.objects.filter(assignment=assignment, student=student).order_by('-created_at').only('status').first()
    return last is None or last.status in RESUBMITTABLE


def _resubmit_open(student: User, assignment: Assignment) -> bool:
    """O'quvchining oxirgi topshirig'i qaytarilganmi: o'qituvchi so'ragan qayta topshirish muddat o'tgan bo'lsa ham qabul qilinadi."""
    last = Submission.objects.filter(assignment=assignment, student=student).order_by('-created_at').only('status').first()
    return last is not None and last.status in RESUBMITTABLE


def _heic_to_jpeg(item):
    """iPhone rasmi (.heic/.heif) JPEG'ga o'tkaziladi: o'qituvchi brauzerda ocha oladi va AI o'qiy oladi. Boshqa fayl o'zgarmaydi."""
    name = item.name or ''
    if Path(name).suffix.lower() not in hw_images.HEIC_EXTENSIONS:
        return item
    if item.size > rules.MAX_FILE_SIZE_MB * 1024 * 1024:
        raise ValidationError({'file': _('Fayl %(size).1f MB; chegara %(max_mb)s MB.') % {
            'size': item.size / 1024 / 1024, 'max_mb': rules.MAX_FILE_SIZE_MB,
        }})
    try:
        data = hw_images.heic_to_jpeg(item.read())
    except hw_images.ImageError:
        raise ValidationError({'file': _("iPhone rasmini (HEIC) o'qib bo'lmadi. JPG yoki PNG yuklang.")})
    return SimpleUploadedFile(f'{Path(name).stem or "rasm"}.jpg', data, content_type='image/jpeg')


def ensure_can_draft(*, student: User, assignment_id) -> None:
    """Topshirish qoralamasi: faqat shu guruh o'quvchisi va faqat unga ko'rinadigan vazifa."""
    a = _get_assignment(assignment_id)
    if not _is_enrolled(student, a.course):
        raise PermissionDenied(_("Bu kursga yozilmagansiz — vazifa topshira olmaysiz."))
    _ensure_visible(student, a)


def submit(*, student: User, assignment_id, upload, extra_uploads=(), comment: str = '', answers=None) -> dict:
    a = _get_assignment(assignment_id)
    if not _is_enrolled(student, a.course):
        raise PermissionDenied(_("Bu kursga yozilmagansiz — vazifa topshira olmaysiz."))
    _ensure_visible(student, a)
    if a.due_at and not a.allow_late and timezone.now() > a.due_at and not _resubmit_open(student, a):
        raise ValidationError({'detail': _("Topshirish muddati tugagan — bu vazifaga endi topshirib bo'lmaydi.")})
    comment = limited_text(comment, 'comment', MAX_SUBMISSION_COMMENT)  # jim qirqilsa o'quvchi javobining oxiri yo'qolardi
    has_questions = a.questions.exists()
    if answers not in (None, '', []) and not has_questions:
        raise ValidationError({'answers': _("Bu vazifada savollar yo'q.")})
    parsed_answers = hw_questions.parse_answers(a, answers) if has_questions else []
    if upload is None and not has_questions and not extra_uploads and not comment:
        # Fayl majburiy emas (2026-11-10): faqat matnli javob (izoh) ham topshiriq bo'ladi
        raise ValidationError({'file': _('Fayl yuklang yoki javobingizni izohga yozing.')})
    if upload is None and not parsed_answers and has_questions:
        raise ValidationError({'answers': _('Javob yoki fayl kerak.')})
    extra_uploads = list(extra_uploads or [])
    if upload is None and extra_uploads:
        upload, extra_uploads = extra_uploads[0], extra_uploads[1:]
    if upload is not None:
        upload = _heic_to_jpeg(upload)
    extra_uploads = [_heic_to_jpeg(item) for item in extra_uploads]
    if (1 if upload is not None else 0) + len(extra_uploads) > MAX_SUBMISSION_FILES:
        raise ValidationError({'files': _("Bir topshiriqda ko'pi bilan %(n)s ta fayl.") % {'n': MAX_SUBMISSION_FILES}})

    for item in ([upload] if upload is not None else []) + list(extra_uploads):
        ext = Path(item.name or '').suffix.lower()
        if ext not in rules.ALLOWED_EXTENSIONS:
            raise ValidationError({'file': _("'%(ext)s' qo'llab-quvvatlanmaydi. Mumkin: %(allowed)s") % {
                'ext': ext, 'allowed': ', '.join(sorted(rules.ALLOWED_EXTENSIONS)),
            }})
        if ext in rules.AUDIO_EXTENSIONS and a.skill_key != 'speaking':
            raise ValidationError({'file': _("Audio faqat Speaking vazifalari uchun.")})
        if item.size > rules.MAX_FILE_SIZE_MB * 1024 * 1024:
            raise ValidationError({'file': _('Fayl %(size).1f MB; chegara %(max_mb)s MB.') % {
                'size': item.size / 1024 / 1024, 'max_mb': rules.MAX_FILE_SIZE_MB,
            }})

    # Bir vazifaga parallel topshirish (ikki marta bosish) ketma-ket bajariladi: vazifa qatori qulflanadi va shart qayta tekshiriladi
    with transaction.atomic():
        Assignment.objects.select_for_update().filter(pk=a.pk).first()
        # Bir marta topshiriladi (2026-12-12): har topshiriq AI tekshiruviga ketadi, cheksiz qayta topshirish AI limitini yeydi.
        # Yangi topshiriq faqat o'qituvchi qayta topshirishni so'raganda (yoki oldingisi texnik xato bilan tugaganda) qabul qilinadi.
        if not can_submit(student, a):
            raise ValidationError({'detail': _(
                "Bu vazifani allaqachon topshirgansiz. Qayta topshirish faqat o'qituvchi so'raganda mumkin."
            )})

        hour_ago = timezone.now() - timedelta(hours=1)
        recent = Submission.objects.filter(student=student, created_at__gte=hour_ago)
        if recent.filter(assignment=a).count() >= MAX_SUBMITS_PER_ASSIGNMENT_HOUR:
            raise ValidationError({'file': _(
                "Bu vazifaga soatiga %(n)s martadan ko'p topshirib bo'lmaydi. Birozdan keyin urinib ko'ring."
            ) % {'n': MAX_SUBMITS_PER_ASSIGNMENT_HOUR}})
        if recent.count() >= MAX_SUBMITS_PER_HOUR:
            raise ValidationError({'file': _(
                "Soatiga %(n)s tadan ko'p fayl topshirib bo'lmaydi. Birozdan keyin urinib ko'ring."
            ) % {'n': MAX_SUBMITS_PER_HOUR}})

        submission = Submission.objects.create(
            assignment=a,
            student=student,
            file=upload if upload is not None else '',
            original_name=original_file_name(upload.name, 'homework') if upload is not None else '',
            comment=comment,
            status=Submission.Status.PENDING_REVIEW,
        )
        for order, extra in enumerate(extra_uploads, start=1):
            SubmissionFile.objects.create(
                submission=submission, file=extra, original_name=original_file_name(extra.name, 'file'), size=extra.size, order=order,
            )
        if has_questions:  # javoblar topshiriq bilan birga saqlanadi: aks holda javobsiz qator qolib, qayta topshirib bo'lmasdi
            hw_questions.save_answers(submission, parsed_answers)
    if has_questions:
        return _finish_question_submission(submission, a)
    has_work = bool(submission.file or extra_uploads or submission.comment)  # fayl yoki izohga yozilgan matnli javob
    if not has_work or not a.ai_check or not _start_ai_check(submission):
        # AI o'chirilgan, sozlanmagan yoki ishlamayapti — o'qituvchi to'g'ridan-to'g'ri baholaydi
        _notify_new_submission(submission)
    else:
        _notify_submission_received(submission)  # AI tekshirmoqda: o'qituvchining ochiq ekrani (0/1) darhol yangilansin
    return _submission_dict(submission)


def _finish_question_submission(submission: Submission, a: Assignment) -> dict:
    """Savolli vazifa topshirildi: testlar darhol baholanadi. Ochiq savol YO'Q bo'lsa natija avtomatik tasdiqlanadi (DONE);
    bor bo'lsa — AI xizmati (`ai_check`) yoki o'qituvchi baholaydi, yakuniy ballni o'qituvchi tasdiqlaydi."""
    percent = hw_questions.percent(submission)
    submission.overall_score = percent
    if a.grading != Assignment.Grading.NONE and percent is not None:
        submission.grade = rules.grade_label(percent)
        submission.grade_value = five_from_percent(percent)
    if not hw_questions.has_open_questions(a):
        submission.status = Submission.Status.DONE
        submission.checked_at = submission.reviewed_at = timezone.now()
        submission.save()
        _notify_reviewed(submission, a.course.teacher, updated=False)
        return _submission_dict(submission)
    submission.save()
    if not (a.ai_check and _start_ai_check(submission)):
        _notify_new_submission(submission)  # ochiq javoblarni o'qituvchi baholaydi
    else:
        _notify_submission_received(submission)
    return _submission_dict(submission)


def _start_ai_check(submission: Submission) -> bool:
    """AI tekshiruvni boshlaydi (tashqi AI-home-checker xizmati). Muvaffaqiyatli bo'lsa topshiriq `checking` holatiga
    o'tadi va natijani `sync_ai_results` (cron) olib keladi.
    AI sozlanmagan yoki xizmat ishlamasa — False qaytaradi, topshiriq o'qituvchiga qo'lda baholashga tushadi."""
    if not ai_client.enabled():
        return False
    attempt, status = submission.check_attempts, submission.status
    try:
        external_id = ai_client.submit(submission, attempt=attempt)
    except ai_client.TaskFileUnreadable as exc:
        logger.warning("Uy vazifasi AI'ga yuborilmadi (%s): vazifa fayli o'qilmadi", submission.id)
        Submission.objects.filter(pk=submission.pk).update(error=str(exc))  # sababi o'qituvchiga ko'rinsin
        submission.error = str(exc)
        return False
    except ai_client.AIServiceError as exc:
        logger.warning('Uy vazifasi AI xizmatiga yuborilmadi (%s): %s', submission.id, exc)
        return False
    except Exception:  # noqa: BLE001 — masalan buzuq fayl: topshiriq allaqachon saqlangan, o'qituvchi xabarsiz qolmasin
        logger.exception('Uy vazifasi AI uchun tayyorlanmadi (%s)', submission.id)
        return False
    # yuborish davomida o'qituvchi baholagan bo'lishi mumkin: faqat holat o'zgarmagan topshiriq `checking` bo'ladi.
    # `updated_at` qo'lda yangilanadi (`update` uni o'zgartirmaydi): kutish muddati shu paytdan hisoblanadi
    started = Submission.objects.filter(pk=submission.pk, status=status, check_attempts=attempt).update(
        status=Submission.Status.CHECKING, ai_external_id=external_id, error='',
        check_attempts=F('check_attempts') + 1, updated_at=timezone.now(),
    )
    submission.refresh_from_db()
    return bool(started)


def _student_label(student: User) -> str:
    return f'{student.first_name} {student.last_name}'.strip() or student.username


def _notify_new_submission(submission: Submission) -> None:
    """O'qituvchiga "yangi topshiriq — baholash kerak" deb xabar beradi.
    Bildirishnoma xatosi topshirishga ta'sir qilmasligi kerak."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    assignment = submission.assignment
    try:
        send_notification(
            sender=submission.student,
            description=(
                lambda: _('«%(course)s»: %(name)s vazifani topshirdi — «%(title)s». Baholashingiz kerak.') % {
                'course': assignment.course.title, 'name': _student_label(submission.student), 'title': assignment.title}
            ),
            target_type=Notification.Target.USER, user_id=assignment.course.teacher_id,
            link_type='submission', link_id=str(submission.id), kind='homework_pending_review',
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logger.warning('homework_pending_review bildirishnomasi yuborilmadi', exc_info=True)


def _notify_submission_received(submission: Submission) -> None:
    """O'qituvchiga "X vazifani topshirdi, AI tekshirmoqda" (`homework_submitted`): topshirish sanog'i (0/1 → 1/1) o'qituvchining
    ochiq ekranida jonli yangilansin. Baholash kerak bo'lganda alohida `homework_pending_review` keladi. Xato topshirishga ta'sir qilmaydi."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    assignment = submission.assignment
    try:
        send_notification(
            sender=submission.student,
            description=lambda: _('«%(course)s»: %(name)s «%(title)s» vazifasini topshirdi.') % {'course': assignment.course.title, 'name': _student_label(submission.student), 'title': assignment.title},
            target_type=Notification.Target.USER, user_id=assignment.course.teacher_id,
            link_type='assignment', link_id=str(assignment.id), kind='homework_submitted',
            data={'assignment_id': str(assignment.id), 'submission_id': str(submission.id)},
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logger.warning('homework_submitted bildirishnomasi yuborilmadi', exc_info=True)


def _notify_reviewed(submission: Submission, teacher: User, updated: bool) -> None:
    """O'qituvchi natijani tasdiqlagach (yoki tuzatgach) o'quvchiga xabar beradi."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    assignment = submission.assignment
    verb = (lambda: _('yangilandi')) if updated else (lambda: _('tayyor'))
    try:
        send_notification(
            sender=teacher,
            description=lambda: _('«%(course)s»: «%(title)s» vazifasi natijasi %(verb)s.') % {'course': assignment.course.title, 'title': assignment.title, 'verb': verb()},
            target_type=Notification.Target.USER, user_id=submission.student_id,
            link_type='submission', link_id=str(submission.id), kind='homework_reviewed',
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logger.warning('homework_reviewed bildirishnomasi yuborilmadi', exc_info=True)
    if submission.share_with_parent:  # o'qituvchi "ota-onaga ko'rsatish"ni o'chirmagan bo'lsa ota-ona ham biladi
        try:
            from apps.accounts.models import ParentChildLink
            from apps.notifications.services import send_event

            parents = list(User.objects.filter(
                is_active=True, child_links__student_id=submission.student_id, child_links__status=ParentChildLink.Status.APPROVED,
            ).distinct())
            if parents:
                send_event(
                    sender=teacher, recipients=parents, kind='homework_reviewed',
                    description=lambda: _('%(name)s: «%(title)s» vazifasi natijasi %(verb)s.') % {'name': _student_label(submission.student), 'title': assignment.title, 'verb': verb()},
                    data={'student_id': str(submission.student_id), 'submission_id': str(submission.id)},
                    link_type='submission', link_id=str(submission.id),
                )
        except Exception:  # noqa: BLE001
            logger.warning('homework_reviewed ota-onaga yuborilmadi', exc_info=True)


def get_submission(*, user: User, submission_id) -> dict:
    s = _get_submission(submission_id)
    is_teacher = s.assignment.course.teacher_id == user.id
    allowed = is_teacher or s.student_id == user.id or _is_parent_of(user, s.student)
    if not allowed:
        raise PermissionDenied(_("Bu topshiriqni ko'rish huquqingiz yo'q."))
    return _submission_dict(s, is_teacher=is_teacher, for_parent=not is_teacher and s.student_id != user.id)


def submission_file(*, user: User, submission_id, index=None) -> tuple:
    s = _get_submission(submission_id)
    allowed = (
        s.student_id == user.id
        or s.assignment.course.teacher_id == user.id
        or _is_parent_of(user, s.student)
    )
    if not allowed:
        raise PermissionDenied(_("Bu faylni ko'rish huquqingiz yo'q."))
    if not s.file and index in (None, '', '0', 0) and not s.extra_files.exists():
        raise NotFound(_("Bu topshiriqda fayl yo'q (faqat matnli javob)."))
    if index not in (None, '', '0', 0):
        files = list(s.extra_files.all())
        position = int(index) if str(index).isdecimal() else 0
        if not 1 <= position <= len(files):
            raise NotFound(_('Fayl topilmadi.'))
        extra = files[position - 1]
        return extra.file.path, extra.original_name
    if not s.file:  # asosiy fayl yo'q, faqat qo'shimchalari bor: birinchisi
        extra = s.extra_files.first()
        return extra.file.path, extra.original_name
    return s.file.path, s.original_name


def recheck(*, user: User, submission_id) -> dict:
    """AI'ni qayta ishga tushiradi (faqat AI xizmati sozlangan bo'lsa). Sozlanmagan bo'lsa
    — tushunarli xato: topshiriqni qo'lda baholash kerak."""
    s = _get_submission(submission_id)
    if s.assignment.course.teacher_id != user.id:
        raise PermissionDenied(_("Qayta tekshirishni faqat kurs o'qituvchisi boshlaydi."))
    if not ai_client.enabled():
        raise ValidationError({'detail': _(
            "AI tekshiruv o'chirilgan. Topshiriqni o'zingiz baholang (ball qo'yib tasdiqlang)."
        )})
    lock = f'homework-recheck:{s.pk}'
    if not cache.add(lock, 1, RECHECK_LOCK_SECONDS):  # tugma ikki marta bosilsa ikkinchi pullik tekshiruv ketmasin
        raise ValidationError({'detail': _("AI tekshiruv allaqachon davom etmoqda.")})
    try:
        s.refresh_from_db()
        if s.status == Submission.Status.CHECKING:
            raise ValidationError({'detail': _("AI tekshiruv allaqachon davom etmoqda.")})
        if s.status == Submission.Status.DONE:
            raise ValidationError({'detail': _("Tasdiqlangan natijani qayta tekshirib bo'lmaydi.")})
        if not _start_ai_check(s):
            if s.status == Submission.Status.DONE:
                raise ValidationError({'detail': _("Tasdiqlangan natijani qayta tekshirib bo'lmaydi.")})
            reason = s.error if s.error == ai_client.TASK_FILE_BLOCKED else _("AI xizmati hozir javob bermayapti. Birozdan keyin urinib ko'ring.")
            raise ValidationError({'detail': reason})
    finally:
        cache.delete(lock)
    return _submission_dict(s, is_teacher=True)


# ── AI natijasini olib kelish (cron: `manage.py sync_homework_ai`) ──────────
def _apply_ai_result(s: Submission, result: dict) -> None:
    result = map_text(result, xml_safe)  # modeldan kelgan boshqaruv belgisi va yarim emoji bazani/PDF'ni yiqitmasin
    score = result.get('overall_score')
    try:
        value = float(score) if score is not None else None
    except (TypeError, ValueError):
        value = None
    if value is not None and not (math.isfinite(value) and 0 <= value <= 100):
        value = None
    grade = rules.grade_label(value) if value is not None else str(result.get('grade') or '')[:40]
    s.ai_result, s.ai_overall_score, s.ai_grade = result, value, grade
    # Yakuniy maydonlar dastlab AI'nikidan nusxa — o'qituvchi tasdiqlaganda ustidan yozadi (AI sarfi `usage` — ichki ma'lumot, natijaga kirmaydi)
    s.result, s.overall_score, s.grade = {k: v for k, v in result.items() if k != 'usage'}, value, grade
    s.error = ''


def _release_for_manual(s: Submission, reason: str = '') -> None:
    s.status = Submission.Status.PENDING_REVIEW
    s.error = reason[:2000]
    s.checked_at = timezone.now()
    s.save()
    _notify_new_submission(s)


def _lock_checking(s: Submission) -> Submission | None:
    """Tashqi xizmatni kutish paytida holat o'zgargan bo'lishi mumkin (boshqa jarayon): qator qulflab qayta o'qiladi."""
    return Submission.objects.select_for_update(of=('self',)).select_related('assignment__course__teacher', 'student').filter(
        pk=s.pk, status=Submission.Status.CHECKING, ai_external_id=s.ai_external_id).first()


def _give_up_checking(s: Submission, reason: str) -> str:
    with transaction.atomic():
        current = _lock_checking(s)
        if current is None:
            return 'skipped'
        _release_for_manual(current, reason)
    return 'failed'


def _sync_one(s: Submission, *, now, too_old: bool) -> str:
    """Bitta topshiriqning natijasi: `done` | `failed` | `waiting` | `skipped` (boshqa jarayon ulgurgan)."""
    if not s.ai_external_id or not ai_client.enabled():
        return _give_up_checking(s, "AI xizmati sozlanmagan — o'zingiz baholang.")
    try:
        payload = ai_client.fetch(s.ai_external_id)
    except ai_client.AIServiceError as exc:
        logger.warning('AI natijasini olib bo\'lmadi (%s): %s', s.id, exc)
        return _give_up_checking(s, "AI xizmati javob bermadi — o'zingiz baholang.") if too_old else 'waiting'
    if not isinstance(payload, dict):
        raise ValueError('AI javobi obyekt emas')
    status = payload.get('status')
    result = payload.get('ai_result') or payload.get('final_result')
    if status in ('pending_review', 'approved') and result:
        if not isinstance(result, dict):
            raise ValueError('AI natijasi obyekt emas')
        with transaction.atomic():
            current = _lock_checking(s)
            if current is None:
                return 'skipped'
            _apply_ai_result(current, result)
            if ai_client.task_file_unread(current.assignment):
                current.error = ai_client.TASK_FILE_SKIPPED
            hw_questions.merge_ai(current, current.ai_result)  # savolli vazifa: AI ballari test ballari bilan birlashtiriladi
            if current.assignment.grading != Assignment.Grading.NONE:
                current.grade_value = five_from_percent(current.overall_score)  # o'qituvchiga 5 ballik taklif (tasdiqlaguncha o'quvchiga ko'rinmaydi)
            current.status = Submission.Status.PENDING_REVIEW
            current.checked_at = now
            current.save()
            _notify_new_submission(current)
        return 'done'
    if status in ('grading_failed', 'not_found'):
        return _give_up_checking(s, "AI baholay olmadi — o'zingiz baholang.")
    return _give_up_checking(s, "AI kutilgandan uzoq ishladi — o'zingiz baholang.") if too_old else 'waiting'


def sync_ai_results(*, now=None, batch: int = 50) -> dict:
    """`checking` topshiriqlar uchun AI xizmatidan natijani oladi. Tayyor bo'lsa — o'qituvchi
    baholashiga (ball AI taklifi bilan to'ldirilgan), xato yoki uzoq kutilsa — qo'lda baholashga.
    Har topshiriq alohida: bitta buzuq javob navbatdagi qolganlarni to'xtatmaydi."""
    now = now or timezone.now()
    give_up = timedelta(minutes=getattr(settings, 'HOMEWORK_AI_GIVE_UP_MINUTES', 15))
    counts = {'done': 0, 'failed': 0, 'waiting': 0, 'skipped': 0}
    pending = Submission.objects.filter(status=Submission.Status.CHECKING).select_related(
        'assignment__course__teacher', 'student').order_by('updated_at')[:batch]
    for s in pending:
        too_old = now - s.updated_at > give_up
        try:
            outcome = _sync_one(s, now=now, too_old=too_old)
        except Exception:  # noqa: BLE001 — sababi log'da; muddati o'tsa o'qituvchiga qo'lda baholashga beriladi
            logger.exception('AI natijasi qayta ishlanmadi (%s)', s.id)
            outcome = _give_up_checking(s, "AI baholay olmadi — o'zingiz baholang.") if too_old else 'waiting'
        counts[outcome] += 1
    del counts['skipped']
    return counts


# ── o'qituvchi baholashi/tasdiqlashi ────────────────────────────────────────
@transaction.atomic
def review_submission(*, teacher: User, submission_id, overall_score=None,
                      grade: str = '', result=None, grade_value=None, share_with_parent=None,
                      teacher_comment=None, answer_scores=None) -> dict:
    """O'qituvchi topshiriqni baholaydi. Vazifa baholash turiga qarab:

      - `five`: `grade_value` 1-5 (yoki eski `overall_score` 0-100 — 5 ballikka o'tkaziladi); `overall_score` = baho*20.
      - `none`: baho yo'q — faqat izoh (`result`) bilan tasdiqlanadi.

    `overall_score` ichki foiz (hisobotlar uchun), foydalanuvchiga ko'rsatiladigan baho — `grade_value` (1-5). `share_with_parent=false` bo'lsa ota-ona
    natijani ko'rmaydi. Tasdiqlangan (DONE) natijani ham tuzatish mumkin — o'quvchiga "natija yangilandi" deb xabar boradi;
    hech narsa o'zgarmagan bo'lsa (tugma qayta bosilgan) xabar takrorlanmaydi."""
    # Qulf: ikki marta tez bosilganda ikkala so'rov ham "birinchi baho" deb xabar yubormasin
    s = Submission.objects.select_for_update(of=('self',)).select_related('assignment__course', 'student').filter(pk=submission_id).first()
    if s is None:
        raise NotFound(_('Topshiriq topilmadi.'))
    if s.assignment.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi baholaydi."))
    if s.status not in (Submission.Status.PENDING_REVIEW, Submission.Status.DONE):
        raise ValidationError(
            _("Faqat baholashni kutayotgan yoki baholangan topshiriqni baholash mumkin.")
        )
    a = s.assignment

    def shown():
        """O'quvchi va ota-ona ko'radigan natija: shu o'zgarsagina "yangilandi" xabari boradi."""
        return (s.overall_score, s.grade_value, s.grade, s.result, s.teacher_comment, s.share_with_parent,
                sorted(s.answers.values_list('question_id', 'final_score')))

    before = shown()
    if answer_scores:  # savolli vazifa: har ochiq javobga ball; umumiy baho berilmasa shulardan hisoblanadi
        percent = hw_questions.apply_teacher_scores(s, answer_scores)
        if percent is not None and grade_value in (None, '') and overall_score is None:
            overall_score = percent

    def number(value, field):
        try:
            number_value = float(value)
        except (TypeError, ValueError):
            raise ValidationError({field: _("Raqam bo'lishi kerak.")}) from None
        if not math.isfinite(number_value):
            raise ValidationError({field: _("Raqam bo'lishi kerak.")})
        return number_value

    if a.grading == Assignment.Grading.NONE:
        s.overall_score, s.grade_value, grade = None, None, ''
        s.grade = ''
    else:
        if grade_value is not None and grade_value != '':
            raw = number(grade_value, 'grade')
            if not 1 <= raw <= 5:
                raise ValidationError({'grade': _("Baho 1 dan 5 gacha bo'lishi kerak.")})
            s.overall_score = raw * 20
            s.grade_value = raw
        elif overall_score is not None:
            percent = number(overall_score, 'overall_score')
            if not 0 <= percent <= 100:
                raise ValidationError({'overall_score': _("Ball 0 dan 100 gacha bo'lishi kerak.")})
            s.overall_score = percent
            s.grade_value = five_from_percent(percent)
        if s.overall_score is None:
            raise ValidationError({'overall_score': _("Baho kiritilishi shart.")})
    if result is not None and not isinstance(result, dict):
        raise ValidationError({'result': _("Natija obyekt (JSON) shaklida bo'lishi kerak.")})
    was_done = s.status == Submission.Status.DONE
    if a.grading != Assignment.Grading.NONE:
        if grade:
            s.grade = limited_text(grade, 'grade', 40)
        elif grade_value not in (None, '') or overall_score is not None or not s.grade:
            s.grade = rules.grade_label(s.overall_score)
    if result is not None:
        s.result = result
        if teacher_comment is None and isinstance(result.get('teacher_comment'), str):
            teacher_comment = result['teacher_comment']  # eski usul: izoh `result` ichida kelgan
    if teacher_comment is not None:
        s.teacher_comment = limited_text(teacher_comment, 'teacher_comment', 2000)
    if share_with_parent is not None:
        s.share_with_parent = bool(_bool(share_with_parent, True))
    s.status = Submission.Status.DONE
    s.reviewed_by = teacher
    s.reviewed_at = timezone.now()
    s.save()
    if not was_done or shown() != before:
        _notify_reviewed(s, teacher, updated=was_done)
    return _submission_dict(s, is_teacher=True)


@transaction.atomic
def request_resubmit(*, teacher: User, submission_id, comment: str = '') -> dict:
    """O'qituvchi topshiriqni qayta topshirishga qaytaradi: holat `resubmit_requested`, o'quvchiga bildirishnoma boradi
    va u yangi fayl yuklay oladi (eskisi tarix sifatida qoladi)."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    s = _get_submission(submission_id)
    if s.assignment.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi qayta topshirishni so'rashi mumkin."))
    s.refresh_from_db(from_queryset=Submission.objects.select_for_update())  # parallel baholash bilan ustma-ust yozmasin
    if s.status in (Submission.Status.CHECKING, Submission.Status.RESUBMIT_REQUESTED):
        raise ValidationError({'detail': _("Bu topshiriq hozir qayta topshirishga qaytarib bo'lmaydigan holatda.")})
    if s.assignment.submissions.filter(student_id=s.student_id, created_at__gt=s.created_at).exists():
        raise ValidationError({'detail': _("O'quvchi bu vazifani keyinroq qayta topshirgan: oxirgi topshiriqni qaytaring.")})
    s.status = Submission.Status.RESUBMIT_REQUESTED
    s.resubmit_comment = limited_text(comment, 'comment', 2000)
    s.resubmit_requested_at = timezone.now()
    s.save(update_fields=['status', 'resubmit_comment', 'resubmit_requested_at', 'updated_at'])
    note = (lambda: ' ' + _('Izoh: %(comment)s') % {'comment': s.resubmit_comment}) if s.resubmit_comment else (lambda: '')
    try:
        send_notification(
            sender=teacher, target_type=Notification.Target.USER, user_id=s.student_id, kind='homework_resubmit',
            description=lambda: _("«%(course)s»: «%(title)s» vazifasini qayta topshirishingiz so'raldi.%(note)s") % {'course': s.assignment.course.title, 'title': s.assignment.title, 'note': note()},
            link_type='assignment', link_id=str(s.assignment_id),
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logger.warning('homework_resubmit bildirishnomasi yuborilmadi', exc_info=True)
    return _submission_dict(s, is_teacher=True)


# ── o'qituvchi AI natijasini tahrirlaydi ──────────────────────────────────────
RESULT_TEXT_FIELDS = ('analysis', 'expected_solution', 'correct_answer', 'student_answer')
RESULT_LIST_FIELDS = ('mistakes', 'suggestions')
SUMMARY_KEYS = ('strengths', 'weaknesses', 'topics_to_review', 'recommendations')
RESULT_TEXT_MAX = 5000
RESULT_LIST_MAX = 30


def _clean_text(value, field: str) -> str:
    if not isinstance(value, str):
        raise ValidationError({field: _("Matn bo'lishi kerak.")})
    return limited_text(value, field, RESULT_TEXT_MAX)


def _clean_lines(value, field: str) -> list:
    if not isinstance(value, list) or len(value) > RESULT_LIST_MAX:
        raise ValidationError({field: _("Ko'pi bilan %(n)s ta matndan iborat ro'yxat bo'lishi kerak.") % {'n': RESULT_LIST_MAX}})
    return [line for line in (_clean_text(item, field) for item in value) if line]


@transaction.atomic
def edit_result(*, teacher: User, submission_id, feedback=None, questions=None, summary=None) -> dict:
    """O'qituvchi AI yozgan izohlarni tahrirlaydi (o'quvchiga ko'rinadigan `result`). Faqat berilgan maydonlar o'zgaradi:
      - `feedback` — umumiy izoh matni;
      - `questions` — `[{question_number, analysis?, expected_solution?, correct_answer?, student_answer?, mistakes?, suggestions?}]`;
      - `summary` — `{strengths?, weaknesses?, topics_to_review?, recommendations?}` (har biri matnlar ro'yxati).
    Ballar bu yerda o'zgarmaydi (baho — `review/`). AI'ning asl natijasi `ai_result` da o'zgarmay qoladi.
    Tasdiqlangan topshiriqda o'quvchiga "natija yangilandi" bildirishnomasi boradi."""
    s = Submission.objects.select_for_update(of=('self',)).select_related('assignment__course').filter(pk=submission_id).first()  # of=self: Postgresda nullable JOIN ni qulflab bo'lmaydi
    if s is None:
        raise NotFound(_('Topshiriq topilmadi.'))
    if s.assignment.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi natijani tahrirlaydi."))
    if s.status not in (Submission.Status.PENDING_REVIEW, Submission.Status.DONE):
        raise ValidationError({'detail': _("Natijani faqat baholashni kutayotgan yoki baholangan topshiriqda tahrirlash mumkin.")})
    if feedback is None and questions is None and summary is None:
        raise ValidationError({'detail': _("Tahrirlanadigan maydon yuborilmadi (feedback, questions yoki summary).")})
    result = dict(s.result) if isinstance(s.result, dict) else {}
    if feedback is not None:
        result['feedback'] = _clean_text(feedback, 'feedback')
    if questions is not None:
        if not isinstance(questions, list):
            raise ValidationError({'questions': _("Ro'yxat bo'lishi kerak.")})
        rows = [dict(row) for row in (result.get('questions') or []) if isinstance(row, dict)]
        by_number = {}
        for position, row in enumerate(rows, start=1):
            try:
                by_number[int(row.get('question_number') or position)] = row
            except (TypeError, ValueError):
                by_number[position] = row
        for edit in questions:
            if not isinstance(edit, dict):
                raise ValidationError({'questions': _("Har bir element obyekt bo'lishi kerak.")})
            try:
                number = int(edit.get('question_number'))
            except (TypeError, ValueError):
                raise ValidationError({'questions': _("`question_number` kerak.")}) from None
            row = by_number.get(number)
            if row is None:
                raise ValidationError({'questions': _("%(n)s-savol natijada yo'q.") % {'n': number}})
            for key in RESULT_TEXT_FIELDS:
                if key in edit:
                    row[key] = _clean_text(edit[key], f'questions.{key}')
            for key in RESULT_LIST_FIELDS:
                if key in edit:
                    row[key] = _clean_lines(edit[key], f'questions.{key}')
        result['questions'] = rows
    if summary is not None:
        if not isinstance(summary, dict):
            raise ValidationError({'summary': _("Obyekt bo'lishi kerak.")})
        current = result.get('summary') if isinstance(result.get('summary'), dict) else {}
        current = dict(current)
        for key in SUMMARY_KEYS:
            if key in summary:
                current[key] = _clean_lines(summary[key], f'summary.{key}')
        result['summary'] = current
    result['edited_by_teacher'] = True
    changed, s.result = result != s.result, result
    s.save(update_fields=['result', 'updated_at'])
    audit.record(action='homework.result_edit', actor=teacher, target=s)
    if changed and s.status == Submission.Status.DONE:
        transaction.on_commit(lambda: _notify_reviewed(s, teacher, updated=True))
    return _submission_dict(s, is_teacher=True)


# ── o'quvchi baho bo'yicha o'qituvchiga yozadi ────────────────────────────────
ASK_TEACHER_MAX = 2000


@transaction.atomic
def ask_teacher(*, student: User, submission_id, text: str, request=None) -> dict:
    """"O'qituvchiga yozish": o'quvchi o'z topshirig'i bo'yicha savolini o'qituvchining SHAXSIY chatiga yozadi (kurs guruhiga
    emas). Xabarga qaysi vazifa ekani avtomatik qo'shiladi (`assignment` kartasi + sarlavha va baho matnda).
    Shaxsiy chat bo'lmasa ochiladi: o'quvchi shu o'qituvchining kursida o'qiydi, so'rov kutilmaydi. O'qituvchi chatni
    bloklagan bo'lsa yozib bo'lmaydi."""
    from apps.chat import services as chat_services
    from apps.chat.models import ChatRoom
    from apps.chat.serializers import MessageSerializer

    s = _get_submission(submission_id)
    if s.student_id != student.id:
        raise PermissionDenied(_("Faqat o'z topshirig'ingiz bo'yicha yoza olasiz."))
    a = s.assignment
    teacher = a.course.teacher
    if not _is_enrolled(student, a.course):
        raise PermissionDenied(_("Bu kursga yozilmagansiz."))
    body = limited_text(text, 'text', ASK_TEACHER_MAX)
    if not body:
        raise ValidationError({'text': _("Xabar bo'sh bo'lishi mumkin emas.")})

    room, created = ChatRoom.objects.select_for_update().get_or_create(
        kind=ChatRoom.Kind.DIRECT, teacher=teacher, student=student,
        defaults={'direct_status': ChatRoom.DirectStatus.ACTIVE},
    )
    if room.direct_status in (ChatRoom.DirectStatus.BLOCKED, ChatRoom.DirectStatus.SPAM):
        raise PermissionDenied(_("O'qituvchi bilan shaxsiy chat yopilgan — unga yozib bo'lmaydi."))
    if room.direct_status != ChatRoom.DirectStatus.ACTIVE:  # kutayotgan so'rov: o'z o'qituvchisi — darhol ochiladi
        room.direct_status = ChatRoom.DirectStatus.ACTIVE
        room.save(update_fields=['direct_status', 'updated_at'])
        created = True
    if created:
        room_ref = room
        transaction.on_commit(lambda: chat_services.realtime.broadcast_direct_room(room_ref, 'direct_open', request))

    grade = ''
    if s.status == Submission.Status.DONE and s.grade_value is not None:
        grade = _(' (baho: %(g)s)') % {'g': f'{s.grade_value:g}'}
    header = _("«%(title)s» uy vazifasi%(grade)s bo'yicha:") % {'title': a.title, 'grade': grade}
    message, _created = chat_services.send_message_ex(user=student, room_id=room.id, text=f'{header}\n{body}')
    message.assignment = a  # chatda vazifa kartasi: o'qituvchi qaysi vazifa ekanini bosib ochadi
    message.save(update_fields=['assignment'])
    audit.record(action='homework.ask_teacher', actor=student, target=s, request=request)
    data = MessageSerializer(message, context={'request': request, 'viewer': student, 'room': room}).data
    return {'room_id': str(room.id), 'message': data}


REMIND_COOLDOWN = 10 * 60


def remind_missing(*, teacher: User, assignment_id, message=None, notify_parents=False) -> dict:
    """Hali topshirmagan (tasdiqlangan) o'quvchilarga eslatma: `{notified}` (+ `parents_notified`, agar `notify_parents` so'ralgan bo'lsa). `message` — o'qituvchi
    tahrirlagan matn (bo'sh bo'lsa standart matn); `notify_parents` — ota-onalarga ham. Bir vazifaga 10 daqiqada bir marta."""
    from django.core.cache import cache

    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    a = _get_assignment(assignment_id)
    if a.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi eslatma yuboradi."))
    if a.status != Assignment.Status.ACTIVE:
        raise ValidationError({'detail': _("Qoralama vazifaga eslatma yuborib bo'lmaydi.")})
    if message is not None and not isinstance(message, str):
        raise ValidationError({'message': _("Matn bo'lishi kerak.")})
    custom = clean_text(message, 'message')
    if len(custom) > 500:
        raise ValidationError({'message': _('Xabar 500 belgidan oshmasligi kerak.')})
    if not cache.add(f'hw:remind:{a.id}', 1, REMIND_COOLDOWN):
        raise ValidationError({'detail': _("Eslatma yaqinda yuborilgan. Birozdan keyin qayta urinib ko'ring."), 'retry_after': REMIND_COOLDOWN})
    submitted = _submitted_ids(a)
    description = custom or (lambda: _('«%(course)s»: «%(title)s» vazifasini hali topshirmadingiz.') % {'course': a.course.title, 'title': a.title})
    missing = [student for student in _audience_students(a) if student.id not in submitted]
    result = {'notified': _notify_students(a, missing, kind='homework_reminder', description=description)}
    if _bool(notify_parents, False):
        parents_notified = 0
        if missing:
            sent = send_notification(
                sender=teacher, description=description, target_type=Notification.Target.PARENTS_OF,
                user_ids=[student.id for student in missing],
                kind='homework_reminder', link_type='assignment', link_id=str(a.id),
            )
            parents_notified = sent.recipients.count()
        result['parents_notified'] = parents_notified  # faqat `notify_parents` so'ralganda
    return result


AI_SUMMARY_TTL = 10 * 60
AI_SUMMARY_SYSTEM = (
    "Sen o'qituvchi yordamchisisan. Berilgan uy vazifasi natijalari (o'quvchilar anonim) asosida guruh bo'yicha qisqa "
    "xulosa va keyingi darsga tavsiyalar yoz. Faqat JSON qaytar: "
    '{"summary": "2-4 gapli umumiy xulosa", "topics": ["qiynalgan mavzular"], '
    '"recommendations": ["aniq tavsiyalar"]}. '
    "O'zbek tilida yoz. Natijalarda yo'q narsani o'ylab topma."
)


def ai_summary(*, teacher: User, assignment_id) -> dict:
    """Guruhga AI xulosa va tavsiya: `{summary, topics, recommendations}`. AI kaliti yo'q bo'lsa 503; topshiriq yo'q bo'lsa 400."""
    from django.core.cache import cache

    a = _get_assignment(assignment_id)
    if a.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi guruh xulosasini ko'radi."))
    if not llm.enabled():
        raise ServiceUnavailable(_("AI xizmati ulanmagan (OPENAI_API_KEY)."))
    latest: dict = {}
    for submission in a.submissions.order_by('-created_at'):
        latest.setdefault(submission.student_id, submission)  # har o'quvchining oxirgisi
    if not latest:
        raise ValidationError({'detail': _("Hali birorta topshiriq yo'q.")})
    digest = []
    for index, submission in enumerate(list(latest.values())[:40], 1):
        digest.append({
            "o'quvchi": index, 'holat': submission.status, 'ball': submission.overall_score, 'baho': submission.grade,
            'on_vaqt': not (a.due_at and submission.created_at > a.due_at),
            'natija': json.dumps(submission.result or {}, ensure_ascii=False)[:500],
        })
    key = f'hw:aisum:{a.id}:{len(latest)}:{max(s.updated_at for s in latest.values()).timestamp()}'
    cached = cache.get(key)
    if cached:
        return _with_summary_meta(a, cached)
    user_prompt = (
        f'Vazifa: «{a.title}» ({a.course.title}). {a.description}\n'
        f'Natijalar ({len(digest)} ta topshiriq):\n{json.dumps(digest, ensure_ascii=False)[:12000]}'
    )
    try:
        with ai_usage.usage_scope(teacher, 'homework', assignment_id):
            data = llm.chat_json(AI_SUMMARY_SYSTEM, user_prompt)
    except llm.LLMError as exc:
        raise ServiceUnavailable(str(exc)) from None

    def texts(value):
        return [str(item).strip() for item in value if str(item).strip()] if isinstance(value, list) else []

    result = {
        'summary': str(data.get('summary') or '').strip(), 'topics': texts(data.get('topics')),
        'recommendations': texts(data.get('recommendations')), 'submissions_count': len(latest),
    }
    cache.set(key, result, AI_SUMMARY_TTL)
    return _with_summary_meta(a, result)


def _with_summary_meta(a: Assignment, result: dict) -> dict:
    """Tayyor xulosani vazifada saqlaydi va `text` + `created_at` bilan qaytaradi (`GET /assignments/{id}/` ham shuni beradi)."""
    if a.ai_summary != result or not a.ai_summary_at:
        a.ai_summary, a.ai_summary_at = result, timezone.now()
        a.save(update_fields=['ai_summary', 'ai_summary_at', 'updated_at'])
    return {**result, 'text': result['summary'], 'created_at': a.ai_summary_at}


def _stored_summary(a: Assignment):
    if not a.ai_summary:
        return None
    return {**a.ai_summary, 'text': a.ai_summary.get('summary', ''), 'created_at': a.ai_summary_at}


def ai_stats(*, teacher: User, period: str = 'today') -> dict:
    """Vazifalar sahifasidagi AI banneri: davr ichida AI tekshirgan topshiriqlar (`checked`) va hozir o'qituvchi
    tasdig'ini kutayotganlar (`pending_confirm`). `period`: today | week | month."""
    from datetime import timedelta

    if period not in ('today', 'week', 'month'):
        raise ValidationError({'period': _("today, week yoki month bo'lishi kerak.")})
    now = timezone.localtime()
    since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == 'week':
        since -= timedelta(days=6)
    elif period == 'month':
        since -= timedelta(days=29)
    mine = Submission.objects.filter(assignment__course__teacher=teacher)
    return {
        'period': period,
        'checked': mine.filter(checked_at__gte=since, ai_result__isnull=False).count(),  # AI tegmagan testlar va AI xatosi sanalmaydi
        'pending_confirm': mine.filter(status=Submission.Status.PENDING_REVIEW, assignment__course__is_deleted=False).count(),
    }


# ── vazifa sahifasida vaqt kuzatuvi ─────────────────────────────────────────
def record_focus(*, student: User, assignment_id, kind: str) -> dict:
    a = _get_assignment(assignment_id)
    if not _is_enrolled(student, a.course):
        raise PermissionDenied(_("Bu kursga yozilmagansiz."))
    _ensure_visible(student, a)
    if kind not in AssignmentFocusEvent.Kind.values:
        raise ValidationError({'kind': _('exit yoki return.')})
    AssignmentFocusEvent.objects.create(assignment=a, student=student, kind=kind)
    return {'ok': True}


def focus_summary(*, assignment_id, student: User, until=None) -> dict:
    """Vazifa sahifasida chiqib-kirish tahlili — jami/eng uzun tashqarida
    o'tgan vaqt va sahifada o'tgan taxminiy vaqt (lessons.focus_summary uslubida,
    lekin dars davomati chegarasi yo'qligi sabab ochiq chiqish `hozir`gacha hisoblanadi).
    `until` — topshirilgan payt: undan keyingi chiqishlar vazifaga aloqador emas (aks holda sahifani yopgan o'quvchining
    "tashqarida" vaqti kunlab o'sib borardi)."""
    rows = AssignmentFocusEvent.objects.filter(assignment_id=assignment_id, student=student)
    if until is not None:
        rows = rows.filter(created_at__lte=until)
    events = list(
        rows
        .order_by('created_at').values_list('kind', 'created_at')
    )
    if not events:
        return {
            'exits': 0, 'away_seconds': 0, 'longest_seconds': 0,
            'on_page_seconds': 0, 'total_seconds': 0, 'timeline': [],
        }
    timeline = []
    total_away = 0.0
    longest = 0.0
    open_exit = None
    for kind, at in events:
        if kind == AssignmentFocusEvent.Kind.EXIT and open_exit is None:
            open_exit = at
        elif kind == AssignmentFocusEvent.Kind.RETURN and open_exit is not None:
            seconds = max(0.0, (at - open_exit).total_seconds())
            timeline.append({'left_at': open_exit, 'returned_at': at, 'seconds': round(seconds)})
            total_away += seconds
            longest = max(longest, seconds)
            open_exit = None
    now = until or timezone.now()
    last_seen = until or events[-1][1]
    if open_exit is not None:
        seconds = max(0.0, (now - open_exit).total_seconds())
        timeline.append({'left_at': open_exit, 'returned_at': None, 'seconds': round(seconds)})
        total_away += seconds
        longest = max(longest, seconds)
        last_seen = now
    total_seconds = max(0.0, (last_seen - events[0][1]).total_seconds())
    return {
        'exits': sum(1 for k, _ in events if k == AssignmentFocusEvent.Kind.EXIT),
        'away_seconds': round(total_away),
        'longest_seconds': round(longest),
        'on_page_seconds': round(max(0.0, total_seconds - total_away)),
        'total_seconds': round(total_seconds),
        'timeline': timeline,
    }


def get_progress_report(*, user: User, student_id=None) -> dict:
    """Uspevaemost hisoboti: fan bo'yicha uy vazifasi bajarilish foizi va
    o'rtacha ball + umumiy (barcha fanlar bo'yicha) yagona ko'rsatkich.

    `student_id` berilmasa — chaqiruvchining o'zi (STUDENT bo'lishi shart).
    Berilsa — faqat APPROVED bog'langan ota-ona ko'ra oladi.

    O'rtacha ballga faqat status=DONE (o'qituvchi tasdiqlagan) topshiriqlar
    kiradi — AI'ning tasdiqlanmagan taklifi (pending_review) hisobga
    olinmaydi, xuddi o'quvchiga alohida submission ko'rinishida ham
    yashirilgani kabi. Bir vazifaga bir necha marta topshirilgan bo'lsa
    (qayta yuklash) — faqat ENG SO'NGGISI hisoblanadi.
    """
    if student_id:
        if not ParentChildLink.objects.filter(
            parent=user, student_id=student_id, status=ParentChildLink.Status.APPROVED,
        ).exists():
            raise PermissionDenied(_("Bu o'quvchining hisobotini ko'rish huquqingiz yo'q."))
        try:
            student = User.objects.get(pk=student_id, role=User.Role.STUDENT)
        except (User.DoesNotExist, ValueError, TypeError):
            raise NotFound(_("O'quvchi topilmadi."))
    else:
        if user.role != User.Role.STUDENT:
            raise ValidationError({'student_id': _('Bu maydon majburiy.')})
        student = user

    courses = list(Course.objects.filter(
        enrollments__student=student, enrollments__status=Enrollment.Status.APPROVED,
    ).distinct())

    # hamma kurs uchun ikki so'rov (har kursga ikkitadan o'rniga)
    latest: dict = {}
    for sub in Submission.objects.filter(assignment__course__in=courses, student=student).select_related('assignment').order_by(
            'assignment_id', '-created_at'):
        latest.setdefault(sub.assignment.course_id, {}).setdefault(sub.assignment_id, sub)
    # Faqat o'quvchi ko'radigan vazifalar (qoralama va boshqalarga berilgani emas) + u allaqachon topshirganlari
    visible: dict = {}
    for course_id, pk in hw_selectors.for_students(
            Assignment.objects.filter(course__in=courses, status=Assignment.Status.ACTIVE), [student.pk],
    ).values_list('course_id', 'pk'):
        visible.setdefault(course_id, set()).add(pk)

    subjects = []
    total_assignments = 0
    total_submitted = 0
    all_scores = []
    for course in courses:
        latest_by_assignment = latest.get(course.id, {})
        submitted_count = len(latest_by_assignment)
        assignments_count = len(visible.get(course.id, set()) | set(latest_by_assignment))
        done_scores = [
            s.overall_score for s in latest_by_assignment.values()
            if s.status == Submission.Status.DONE and s.overall_score is not None
        ]
        avg_score = round(sum(done_scores) / len(done_scores), 1) if done_scores else None

        subjects.append({
            'course_id': str(course.id), 'course_title': course.title, 'subject': course.subject,
            'assignments_total': assignments_count, 'assignments_submitted': submitted_count,
            'completion_pct': (
                round(submitted_count / assignments_count * 100, 1) if assignments_count else 0.0
            ),
            'avg_score': avg_score,
        })
        total_assignments += assignments_count
        total_submitted += submitted_count
        all_scores.extend(done_scores)

    return {
        'student_id': str(student.id),
        'subjects': subjects,
        'overall': {
            'assignments_total': total_assignments,
            'assignments_submitted': total_submitted,
            'completion_pct': (
                round(total_submitted / total_assignments * 100, 1) if total_assignments else 0.0
            ),
            'avg_score': round(sum(all_scores) / len(all_scores), 1) if all_scores else None,
        },
    }
