"""Quizzes service qatlami — barcha yozuvchi biznes-logika shu yerda."""
import logging
import random
import uuid
from datetime import timedelta
from pathlib import Path

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.core import audit
from apps.core.limits import limited_text
from apps.core.text import clean_text
from apps.lessons.models import Course, Enrollment, Lesson

from . import (
    docx_import,
    google_docs_import,
    google_forms_scrape,
    grading,
    template_export,
    test_creator_import,
    xlsx_import,
)
from .models import AnswerResponse, Option, Question, QuestionGroup, QuestionImage, Quiz, QuizAttempt, QuizSession

logger = logging.getLogger('apps')

_IMPORT_PARSERS = {
    '.docx': docx_import.parse_docx_questions,
    '.xlsx': xlsx_import.parse_xlsx_questions,
    '.json': test_creator_import.parse_test_creator_json,  # Test-creator eksporti
}

_ENROLLED = Enrollment.Status.APPROVED


def _enrolled_students(course: Course):
    return User.objects.filter(enrollments__course=course, enrollments__status=_ENROLLED)


def audience_students(quiz: Quiz):
    """Testni ocha oladigan o'quvchilar: belgilangan bo'lsa — faqat shular (va hali guruhda bo'lganlari), aks holda
    guruhdagi hamma tasdiqlangan o'quvchi. Guruhsiz testda bo'sh."""
    if quiz.course_id is None:
        return User.objects.none()
    students = _enrolled_students(quiz.course).distinct()
    if quiz.assigned_students.exists():
        students = students.filter(assigned_quizzes=quiz)
    return students


def can_attend(quiz: Quiz, student: User) -> bool:
    if quiz.course_id is None or not _enrolled_students(quiz.course).filter(pk=student.pk).exists():
        return False
    return not quiz.assigned_students.exists() or quiz.assigned_students.filter(pk=student.pk).exists()


@transaction.atomic
def set_audience(*, teacher: User, quiz: Quiz, student_ids) -> list:
    """Testni guruhning faqat ba'zi o'quvchilariga berish. `student_ids` bo'sh/None yoki guruhning hamma o'quvchisi
    bo'lsa — cheklov olib tashlanadi (hamma). Yangi qo'shilgan o'quvchilarga e'lon qilingan test haqida xabar boradi.
    Qaytaradi: yangi qo'shilgan o'quvchilar ro'yxati."""
    if not _is_owner(quiz, teacher):
        raise PermissionDenied(_('Bu test sizga tegishli emas.'))
    if quiz.course_id is None:
        raise ValidationError({'student_ids': _("Guruhsiz testni o'quvchilarga ajratib bo'lmaydi — avval guruhga bering.")})
    ids = {str(i) for i in (student_ids or [])}
    enrolled = {str(u.pk): u for u in _enrolled_students(quiz.course).distinct()}
    unknown = ids - set(enrolled)
    if unknown:
        raise ValidationError({'student_ids': _("Ba'zi o'quvchilar bu guruhda emas.")})
    Quiz.objects.select_for_update(no_key=True).values_list('pk', flat=True).get(pk=quiz.pk)  # ikki marta saqlash bitta xabar bersin
    before = set(quiz.assigned_students.values_list('pk', flat=True))
    everyone_before = not before
    if not ids or ids == set(enrolled):
        quiz.assigned_students.clear()
        newly = [] if everyone_before else [u for u in enrolled.values() if u.pk not in before]
    else:
        quiz.assigned_students.set([enrolled[i] for i in ids])
        # hamma ilgari ham ko'rgan edi (xabar olgan) — faqat cheklangan ro'yxatga keyin qo'shilganlarga xabar boradi
        newly = [] if everyone_before else [enrolled[i] for i in ids if enrolled[i].pk not in before]
    return newly


def notify_newly_assigned(quiz: Quiz, students) -> None:
    """Keyin ro'yxatga qo'shilgan o'quvchilarga e'lon qilingan (ochiq) test haqida xabar."""
    if students and quiz.status == Quiz.Status.PUBLISHED and (quiz.opens_at is None or quiz.opens_at <= timezone.now()):
        transaction.on_commit(lambda: _notify_students(quiz, students))


def _notify_students(quiz: Quiz, students) -> None:
    from apps.notifications.services import send_event

    try:
        send_event(
            sender=quiz.course.teacher, recipients=students, kind='new_quiz', link_type='quiz', link_id=str(quiz.id),
            description=lambda: _("«%(course)s»: yangi test qo'shildi — «%(title)s».") % {'course': quiz.course.title, 'title': quiz.title or quiz.topic},
        )
    except Exception:  # noqa: BLE001 — xabar testning saqlanishini to'xtatmasin
        logger.exception('new_quiz bildirishnomasi yuborilmadi: %s', quiz.pk)


def _is_owner(quiz: Quiz, teacher: User) -> bool:
    if quiz.author_id == teacher.id:
        return True
    return quiz.course_id is not None and quiz.course.teacher_id == teacher.id


def _used_in_exam(quiz: Quiz) -> bool:
    """Test imtihon (mock test) bo'limiga biriktirilgan bo'lsa — savollarini
    o'zgartirish/o'chirish o'quvchilar javoblarini (ExamAnswer) buzadi."""
    from apps.exams.models import ExamSection

    return ExamSection.objects.filter(quiz=quiz).exists()


def _notify_new_quiz(quiz: Quiz) -> None:
    """apps.homework._notify_new_assignment bilan bir xil naqsh — real-time
    push (WebSocket) send_notification ichida avtomatik bo'ladi."""
    _notify_students(quiz, audience_students(quiz))


T = Question.Type


def _build_answer_key(q_data: dict) -> dict:
    qtype = q_data.get('type', T.SINGLE)
    if qtype == T.TRUE_FALSE:
        return {'correct_bool': bool(q_data['correct_bool'])}
    if qtype == T.NUMERIC:
        return {
            'accepted_answers': [a.strip() for a in q_data['accepted_answers']],
            'tolerance': float(q_data.get('tolerance') or 0),
        }
    if qtype == T.TEXT:
        return {
            'accepted_answers': [a.strip() for a in q_data['accepted_answers']],
            'case_sensitive': bool(q_data.get('case_sensitive')),
        }
    if qtype == T.ESSAY:
        return {'min_words': int(q_data.get('min_words') or 0)}
    if qtype == T.MATCHING:
        # Chap/o'ng elementlarga alohida ID — aks holda o'quvchi ko'rinishida
        # ID'lar juftni oshkor qilib qo'yadi.
        return {'pairs': [
            {'left_id': uuid.uuid4().hex, 'right_id': uuid.uuid4().hex,
             'left': p['left'].strip(), 'right': p['right'].strip()}
            for p in q_data['pairs']
        ]}
    if qtype == T.FILL_BLANK:
        return {'blanks': [
            {'answers': [a.strip() for a in b['answers']]} for b in q_data['blanks']
        ]}
    return {}


def _group_for(q_data: dict, groups: list, index: int):
    group_index = q_data.get('group')
    if group_index is None:
        return None
    if group_index >= len(groups):
        raise ValidationError({
            'questions': _("%(n)s-savol mavjud bo'lmagan guruhga ishora qilmoqda.") % {'n': index + 1},
        })
    return groups[group_index]


def sync_groups(quiz: Quiz, groups_data: list) -> list:
    """`groups_data` bo'yicha test guruhlarini moslaydi: `id` berilganlar saqlanadi
    (audio yo'qolmaydi), qolganlari yangi yaratiladi, ro'yxatda yo'qlari
    o'chiriladi (ularning savollari guruhsiz qoladi). Tartib ro'yxat tartibi."""
    existing = {g.id: g for g in quiz.groups.all()}
    result, kept = [], set()
    for order, data in enumerate(groups_data):
        group = existing.get(data.get('id'))
        if group is None:
            group = QuestionGroup(quiz=quiz)
        elif group.id in kept:
            raise ValidationError({'groups': _("Bir guruh ikki marta ko'rsatilgan.")})
        group.order = order
        group.title = data.get('title', '')
        group.passage = data.get('passage', '')
        if 'transcript' in data:
            group.transcript = data['transcript']
        group.save()
        kept.add(group.id)
        result.append(group)
    for group_id, group in existing.items():
        if group_id not in kept:
            group.delete()
    return result


def _create_question(quiz: Quiz, index: int, q_data: dict, groups: list = ()) -> Question:
    qtype = q_data.get('type', T.SINGLE)
    question = Question.objects.create(
        quiz=quiz, type=qtype, text=q_data['text'], points=q_data.get('points', 2),
        order=q_data.get('order', index), answer_key=_build_answer_key(q_data),
        group=_group_for(q_data, list(groups), index),
        image=q_data.get('image'), text_after=q_data.get('text_after') or '',
    )
    if qtype in (T.SINGLE, T.MULTIPLE):
        for o_index, o_data in enumerate(q_data['options']):
            Option.objects.create(
                question=question, text=o_data['text'],
                is_correct=o_data.get('is_correct', False), order=o_data.get('order', o_index),
            )
    elif qtype == T.ORDERING:
        # Option.order — TO'G'RI tartib.
        for o_index, item in enumerate(q_data['items']):
            Option.objects.create(question=question, text=item.strip(), order=o_index)
    return question


def display_name(title: str, topic: str = '') -> str:
    """Ro'yxatda ko'rinadigan nom: `title`, bo'sh bo'lsa `topic`."""
    return clean_text(title, 'title') or clean_text(topic, 'topic')


def _own_names(teacher: User, exclude=None) -> set:
    rows = Quiz.objects.filter(author=teacher, source_quiz__isnull=True)
    if exclude is not None:
        rows = rows.exclude(pk=exclude.pk)
    return {display_name(title, topic).casefold() for title, topic in rows.values_list('title', 'topic').iterator()}


def free_name(teacher: User, base: str) -> str:
    """Tizim o'zi qo'yadigan nom (mini-test, bankdan test): band bo'lsa `(2)`, `(3)`... qo'shiladi. O'qituvchi bu nomni yozmagan,
    shuning uchun undan "boshqa nom qo'ying" deb so'rab bo'lmaydi."""
    taken, name, number = _own_names(teacher), base[:200], 1
    while name.casefold() in taken:
        number += 1
        suffix = f' ({number})'
        name = f'{base[:200 - len(suffix)]}{suffix}'
    return name


def ensure_unique_name(*, teacher: User, title: str, topic: str = '', exclude=None) -> None:
    """O'qituvchida bir xil nomli test bo'lmaydi (2026-12-18): ko'rinadigan nom (`title`, bo'sh bo'lsa `topic`) uning
    boshqa (asl, nusxa emas) testida bor bo'lsa — 400, nom o'zgartirilmaydi, o'qituvchi boshqa nom qo'yadi. Katta-kichik
    harf va chetdagi bo'shliq farqlanmaydi. Guruhga berilgan nusxalar asl test nomini saqlaydi, ular hisobga olinmaydi."""
    name = display_name(title, topic)
    if not name:
        return
    if name.casefold() in _own_names(teacher, exclude):
        raise ValidationError({'title': _("«%(name)s» nomli test sizda allaqachon bor. Boshqa nom qo'ying.") % {'name': name}})


@transaction.atomic
def create_quiz(
    *, teacher: User, topic: str, questions: list, course: Course | None = None,
    subject: str = '', lesson: Lesson | None = None, title: str = '', description: str = '',
    due_at=None, opens_at=None, status: str = Quiz.Status.PUBLISHED, groups: list | None = None,
    student_ids=None, time_limit_minutes=None, max_attempts=None, questions_per_attempt=None, check_name: bool = True,
) -> Quiz:
    """`check_name=False` — faqat fonda tugaydigan AI test uchun (nom so'rov paytida tekshirilgan; to'qnashsa test qoralama
    qoladi va band nom bilan e'lon qilinmaydi, qarang `publish_quiz`)."""
    if not topic.strip():
        raise ValidationError({'topic': _('Mavzu bo\'sh bo\'lishi mumkin emas.')})
    if course is None:
        # Guruh ham, fan ham majburiy emas (2026-11-10): guruhsiz test faqat muallifga ko'rinadi, keyin guruhga beriladi
        if lesson is not None:
            raise ValidationError({'lesson': _("Guruhsiz testni darsga biriktirib bo'lmaydi.")})
    else:
        if course.teacher_id != teacher.id:
            raise PermissionDenied(_('Bu kurs sizga tegishli emas.'))
        if lesson is not None and lesson.course_id != course.id:
            raise ValidationError({'lesson': _('Bu dars ushbu kursga tegishli emas.')})
        subject = course.subject  # guruh testi fanini kursdan oladi

    _check_limits(
        question_count=len(questions), has_groups=any(q.get('group') is not None for q in questions),
        time_limit_minutes=time_limit_minutes, max_attempts=max_attempts, questions_per_attempt=questions_per_attempt,
    )
    if check_name:
        ensure_unique_name(teacher=teacher, title=title, topic=topic)
    quiz = Quiz.objects.create(
        course=course, author=teacher, subject=subject, lesson=lesson, topic=topic, title=title,
        description=description, due_at=due_at, opens_at=opens_at, status=status,
        time_limit_minutes=time_limit_minutes, max_attempts=max_attempts, questions_per_attempt=questions_per_attempt,
    )
    group_objs = sync_groups(quiz, groups or [])
    for q_index, q_data in enumerate(questions):
        _create_question(quiz, q_index, q_data, group_objs)
    if student_ids:
        set_audience(teacher=teacher, quiz=quiz, student_ids=student_ids)

    # Faqat DARHOL ochiq, e'lon qilingan test uchun bildirishnoma yuboriladi —
    # kelajakdagi "ochilish kuni"si bo'lgan yoki qoralama testda hali ko'ra
    # olmaydigan havolaga bildirishnoma yuborish chalkashlik keltirib chiqaradi.
    if status == Quiz.Status.PUBLISHED:
        _notify_if_open(quiz)
    return quiz


def _notify_if_open(quiz: Quiz) -> bool:
    """Test ochiq va guruhga hali xabar berilmagan bo'lsa xabar beradi (bir marta, `notified_at`). Qaytaradi: xabar berildimi."""
    now = timezone.now()
    if quiz.course_id is None or (quiz.opens_at is not None and quiz.opens_at > now):
        return False
    if not Quiz.objects.filter(pk=quiz.pk, notified_at__isnull=True).update(notified_at=now):
        return False
    quiz.notified_at = now
    transaction.on_commit(lambda: _notify_new_quiz(quiz))
    return True


def notify_opened_quizzes() -> int:
    """Rejalashtiruvchi: ochilish vaqti kelgan, xabari hali yuborilmagan testlar. Imtihonga biriktirilgan test e'lon qilinmaydi."""
    from apps.exams.models import ExamSection

    now = timezone.now()
    due = Quiz.objects.filter(
        status=Quiz.Status.PUBLISHED, course__isnull=False, notified_at__isnull=True, opens_at__lte=now,
    ).filter(Q(due_at__isnull=True) | Q(due_at__gt=now)).exclude(
        pk__in=ExamSection.objects.filter(quiz__isnull=False).values('quiz_id'),
    ).select_related('course__teacher')
    sent = 0
    for quiz in due:
        with transaction.atomic():
            sent += _notify_if_open(quiz)
    return sent


def incomplete_questions(quiz: Quiz) -> list:
    """E'lon qilish uchun yetarli bo'lmagan savollarning raqamlari (1 dan) —
    `QuestionWriteSerializer` (draft bo'lmagan) qoidalari bilan bir xil."""
    problems = []
    for number, question in enumerate(quiz.questions.prefetch_related('options'), start=1):
        options = list(question.options.all())
        correct = sum(1 for o in options if o.is_correct)
        if question.type == Question.Type.SINGLE:
            bad = len(options) < 2 or correct != 1
        elif question.type == Question.Type.MULTIPLE:
            bad = len(options) < 2 or correct < 1
        elif question.type == Question.Type.ORDERING:
            bad = len(options) < 2
        else:
            bad = False  # boshqa turlar yaratishda to'liq validatsiya qilinadi
        if bad:
            problems.append(number)
    return problems


@transaction.atomic
def publish_quiz(*, teacher: User, quiz: Quiz) -> Quiz:
    """Qoralamani e'lon qiladi — barcha savolda to'g'ri javob belgilangan
    bo'lishi shart. Allaqachon e'lon qilingan bo'lsa, hech narsa qilmaydi."""
    if not _is_owner(quiz, teacher):
        raise PermissionDenied(_('Bu test sizga tegishli emas.'))
    if quiz.status == Quiz.Status.PUBLISHED:
        return quiz
    if not quiz.questions.exists():
        raise ValidationError({'questions': _("Kamida 1 ta savol bo'lishi kerak.")})
    if quiz.source_quiz_id is None:  # AI tayyorlagan qoralama band nom bilan e'lon qilinmasin — avval nomini o'zgartirish kerak
        ensure_unique_name(teacher=teacher, title=quiz.title, topic=quiz.topic, exclude=quiz)
    problems = incomplete_questions(quiz)
    if problems:
        raise ValidationError({'questions': _(
            "Quyidagi savollarda to'g'ri javob belgilanmagan yoki variantlar yetarli emas: %(numbers)s."
        ) % {'numbers': ', '.join(str(n) for n in problems)}})
    quiz.status = Quiz.Status.PUBLISHED
    quiz.save(update_fields=['status'])
    _notify_if_open(quiz)
    return quiz


def save_imported_quiz(
    *, teacher: User, preview: dict, topic: str, course=None, subject: str = '', title: str = '', check_name: bool = True,
) -> Quiz:
    """Import natijasini (preview) DARHOL DB'ga doimiy yozadi — `draft` holatida
    (o'quvchiga ko'rinmaydi, to'g'ri javobsiz savollar ruxsat). O'qituvchi
    keyin `PATCH` bilan tahrirlab, `publish` bilan e'lon qiladi."""
    return create_quiz(
        teacher=teacher, topic=topic, course=course, subject=subject,
        title=title or preview.get('title', '') or '', description=preview.get('description', '') or '',
        questions=preview['questions'], status=Quiz.Status.DRAFT, check_name=check_name,
    )


def import_quiz_file(*, upload) -> dict:
    """`.docx` yoki `.xlsx` faylni parse qilib preview qaytaradi — HECH NARSA
    DB'ga yozilmaydi. O'qituvchi preview'ni ko'rib (kerak bo'lsa tahrirlab)
    `create_quiz`'ga (yuqoridagi, mavjud endpoint) yuboradi."""
    if upload is None:
        raise ValidationError({'file': _('Fayl majburiy.')})
    ext = Path(upload.name or '').suffix.lower()
    parser = _IMPORT_PARSERS.get(ext)
    if parser is None:
        raise ValidationError({'file': _("Faqat .docx, .xlsx yoki .json (Test-creator) fayl qo'llab-quvvatlanadi.")})
    if upload.size > docx_import.MAX_IMPORT_FILE_SIZE_MB * 1024 * 1024:
        raise ValidationError({'file': _('Fayl %(size).1f MB; chegara %(max_mb)s MB.') % {
            'size': upload.size / 1024 / 1024, 'max_mb': docx_import.MAX_IMPORT_FILE_SIZE_MB,
        }})

    try:
        result = parser(upload)
    except Exception as exc:
        raise ValidationError({'file': _("Faylni o'qib bo'lmadi: %(error)s") % {'error': str(exc)}}) from exc
    if not result['questions']:
        raise ValidationError({'file': _('Fayldan birorta ham savol topilmadi.')})
    return result


def import_google_doc(*, url: str) -> dict:
    """Ochiq (public) Google Docs havolasidan preview qaytaradi — `.docx`
    import bilan bir xil format, HECH NARSA DB'ga yozilmaydi."""
    url = clean_text(url, 'url')
    if not url:
        raise ValidationError({'url': _('Havola majburiy.')})
    result = google_docs_import.parse_google_doc(url=url)
    if not result['questions']:
        raise ValidationError({'url': _('Hujjatdan birorta ham savol topilmadi.')})
    return result


def import_google_form(*, url: str) -> dict:
    """Ochiq (public) Google Forms havolasidan preview qaytaradi — TO'G'RI
    JAVOBLAR ANIQLANMAYDI (Google buni ochiq sahifaga yubormaydi), barcha
    savol `warnings`da belgilanadi. HECH NARSA DB'ga yozilmaydi."""
    url = clean_text(url, 'url')
    if not url:
        raise ValidationError({'url': _('Havola majburiy.')})
    result = google_forms_scrape.parse_google_form(url=url)
    if not result['questions']:
        raise ValidationError({'url': _('Formadan birorta ham qo\'llab-quvvatlanadigan savol topilmadi.')})
    return result


MAX_TEXT_IMPORT_CHARS = 100_000


def import_text(*, text: str) -> dict:
    """Joylangan matndan (masalan ChatGPT yozgan) preview qaytaradi — `.docx` import bilan bir xil format
    ("1. Savol", "A) variant", "Javob: B"). HECH NARSA DB'ga yozilmaydi."""
    text = clean_text(text, 'text')
    if not text:
        raise ValidationError({'text': _('Matn majburiy.')})
    if len(text) > MAX_TEXT_IMPORT_CHARS:
        raise ValidationError({'text': _("Matn juda uzun: %(max)s belgigacha.") % {'max': MAX_TEXT_IMPORT_CHARS}})
    lines = [docx_import._normalize(line) for line in text.splitlines() if line.strip()]
    result = docx_import.parse_lines(lines)
    if not result['questions']:
        raise ValidationError({'text': _("Matndan birorta ham savol topilmadi. Format: «1. Savol», «A) variant», «Javob: B».")})
    return result


def build_quiz_template(*, fmt: str, count) -> bytes:
    """Bo'sh shablon fayl (.docx / .xlsx) — `count` ta bo'sh savol bloki bilan,
    import parserlariga mos formatda (`template_export.py`)."""
    clamped = template_export.clamp_count(count)
    if fmt == 'docx':
        return template_export.build_docx_template(clamped)
    if fmt == 'xlsx':
        return template_export.build_xlsx_template(clamped)
    raise ValidationError({'format': _("Format faqat 'docx' yoki 'xlsx' bo'lishi mumkin.")})


_EDITABLE_FIELDS = (
    'topic', 'title', 'description', 'due_at', 'opens_at', 'questions', 'groups', 'status', 'course', 'student_ids',
    'time_limit_minutes', 'max_attempts', 'questions_per_attempt',
)


@transaction.atomic
def update_quiz(*, teacher: User, quiz: Quiz, **fields) -> Quiz:
    """Metadata (mavzu/nom/tavsif/muddat/ochilish vaqti) va ixtiyoriy
    `questions` (berilsa — to'liq almashtiriladi, yaratishdagi bilan bir
    xil validatsiya/saqlash). Testda allaqachon urinish(lar) bo'lsa,
    savollarni o'zgartirish RAD ETILADI — aks holda o'quvchining natijasi
    (AnswerResponse) endi mavjud bo'lmagan savolga ishora qilib qolardi
    (Question CASCADE — savol o'chsa, unga tegishli javoblar ham o'chadi)."""
    if not _is_owner(quiz, teacher):
        raise PermissionDenied(_('Bu test sizga tegishli emas.'))
    unknown = set(fields) - set(_EDITABLE_FIELDS)
    if unknown:
        raise ValidationError({f: _("Bu maydonni o'zgartirib bo'lmaydi.") for f in unknown})
    if 'topic' in fields and not fields['topic'].strip():
        raise ValidationError({'topic': _('Mavzu bo\'sh bo\'lishi mumkin emas.')})

    questions = fields.pop('questions', None)
    groups = fields.pop('groups', None)
    new_course = fields.pop('course', None)
    requested_status = fields.pop('status', None)
    student_ids = fields.pop('student_ids', None)
    if {'time_limit_minutes', 'max_attempts', 'questions_per_attempt'} & set(fields):
        _check_limits(
            question_count=len(questions) if questions is not None else quiz.questions.count(),
            has_groups=bool(groups) if groups is not None else quiz.groups.exists(),
            time_limit_minutes=fields.get('time_limit_minutes'), max_attempts=fields.get('max_attempts'),
            questions_per_attempt=fields.get('questions_per_attempt'),
        )
    moved = False
    if new_course is not None and new_course.id != quiz.course_id:
        # Faqat guruhsiz (fan bo'yicha, masalan AI yaratgan) testni o'z guruhiga biriktirish mumkin
        if quiz.course_id is not None:
            raise ValidationError({'course': _("Test allaqachon guruhga biriktirilgan.")})
        if new_course.teacher_id != teacher.id:
            raise PermissionDenied(_('Bu guruh sizga tegishli emas.'))
        # Testning o'z fani saqlanadi (masalan, ingliz tili testi fizika guruhiga berilsa ham "Ingliz tili" bo'lib
        # qoladi); fani bo'sh bo'lsagina guruhning fani qo'yiladi
        quiz.course, quiz.subject, moved = new_course, quiz.subject or new_course.subject, True
        quiz.save(update_fields=['course', 'subject'])
    if requested_status == Quiz.Status.DRAFT and quiz.status == Quiz.Status.PUBLISHED:
        raise ValidationError({'status': _("E'lon qilingan testni qoralamaga qaytarib bo'lmaydi.")})
    newly_assigned = []
    if student_ids is not None:
        newly_assigned = set_audience(teacher=teacher, quiz=quiz, student_ids=student_ids)
    if questions is not None:
        if QuizAttempt.objects.filter(quiz=quiz).exists():
            raise ValidationError({
                'questions': _("Bu testda allaqachon urinish(lar) bor — savollarni o'zgartirib bo'lmaydi."),
            })
        if _used_in_exam(quiz):
            raise ValidationError({
                'questions': _("Bu test imtihonga biriktirilgan — savollarni o'zgartirib bo'lmaydi."),
            })
        # `groups` berilmasa — mavjud guruhlar o'z tartibida saqlanadi (savollar
        # ularga tartib raqami bilan ishora qiladi), audio yo'qolmaydi.
        group_objs = sync_groups(quiz, groups) if groups is not None else list(quiz.groups.all())
        quiz.questions.all().delete()
        for q_index, q_data in enumerate(questions):
            _create_question(quiz, q_index, q_data, group_objs)
    elif groups is not None:
        sync_groups(quiz, groups)

    if ('title' in fields or 'topic' in fields) and quiz.source_quiz_id is None:
        ensure_unique_name(
            teacher=teacher, title=fields.get('title', quiz.title), topic=fields.get('topic', quiz.topic), exclude=quiz,
        )
    for field, value in fields.items():
        setattr(quiz, field, value)
    if fields:
        quiz.save(update_fields=list(fields))

    # Qoralama saqlanganda, agar TO'LIQ bo'lsa (har savolda to'g'ri javob bor),
    # avtomatik e'lon qilinadi. To'liq bo'lmasa qoralama bo'lib qoladi (progress
    # yo'qolmaydi) — faqat `status: "published"` ANIQ so'ralgan bo'lsa 400.
    # `status: "draft"` — ataylab qoralamada ushlab turish.
    published_now = False
    if quiz.status == Quiz.Status.DRAFT and requested_status != Quiz.Status.DRAFT:
        complete = quiz.questions.exists() and not incomplete_questions(quiz)
        if complete and quiz.source_quiz_id is None:
            try:
                ensure_unique_name(teacher=teacher, title=quiz.title, topic=quiz.topic, exclude=quiz)
            except ValidationError:
                if requested_status == Quiz.Status.PUBLISHED:
                    raise  # e'lon aniq so'ralgan — "boshqa nom qo'ying"
                complete = False  # band nomli qoralama o'zicha e'lon qilinmaydi
        if complete:
            quiz.status = Quiz.Status.PUBLISHED
            quiz.save(update_fields=['status'])
            published_now = True
        elif requested_status == Quiz.Status.PUBLISHED:
            publish_quiz(teacher=teacher, quiz=quiz)  # tushunarli 400 xabari uchun
    # e'lon qilindi, guruhga tushdi yoki ochilish vaqti oldinga surildi: guruh hali xabar olmagan bo'lsa hammaga
    announced = quiz.status == Quiz.Status.PUBLISHED and _notify_if_open(quiz)
    if newly_assigned and not announced and not moved and not published_now and quiz.status == Quiz.Status.PUBLISHED:
        if quiz.opens_at is None or quiz.opens_at <= timezone.now():
            transaction.on_commit(lambda: _notify_students(quiz, newly_assigned))  # keyin qo'shilgan o'quvchilarga xabar
    return quiz


@transaction.atomic
def assign_copy(
    *, teacher: User, quiz: Quiz, course: Course, opens_at=None, due_at=None, student_ids=None,
    time_limit_minutes=None, max_attempts=None, questions_per_attempt=None,
) -> Quiz:
    """Testni guruhga NUSXALAB berish: asl test (bankda yoki boshqa guruhda) o'zgarmaydi, guruhga yangi nusxa tushadi
    (savollar, variantlar, to'g'ri javoblar, matn/audio guruhlari, rasmlar). Nusxada `source_quiz` — asl test."""
    if not _is_owner(quiz, teacher):
        raise PermissionDenied(_('Bu test sizga tegishli emas.'))
    if course.teacher_id != teacher.id:
        raise PermissionDenied(_('Bu guruh sizga tegishli emas.'))
    questions = list(quiz.questions.prefetch_related('options').order_by('order', 'created_at'))
    if not questions:
        raise ValidationError({'detail': _("Testda savol yo'q.")})
    _check_limits(
        question_count=len(questions), has_groups=quiz.groups.exists(), time_limit_minutes=time_limit_minutes,
        max_attempts=max_attempts, questions_per_attempt=questions_per_attempt,
    )
    root = quiz.source_quiz or quiz  # nusxadan nusxa olinsa ham asl testga ishora qiladi
    copy = Quiz.objects.create(
        course=course, author=teacher, subject=quiz.subject or course.subject, topic=quiz.topic, title=quiz.title,
        description=quiz.description, status=quiz.status, due_at=due_at, opens_at=opens_at, source_quiz=root,
        time_limit_minutes=time_limit_minutes, max_attempts=max_attempts, questions_per_attempt=questions_per_attempt,
    )
    group_map = {}
    for group in quiz.groups.all():
        new_group = QuestionGroup.objects.create(
            quiz=copy, order=group.order, title=group.title, passage=group.passage, transcript=group.transcript,
        )
        if group.audio:  # fayl nusxasi: bittasi o'chsa (post_delete) ikkinchisining audiosi yo'qolmasin
            from django.core.files.base import ContentFile

            try:
                with group.audio.open('rb') as handle:
                    new_group.audio.save(group.audio.name.rsplit('/', 1)[-1], ContentFile(handle.read()), save=True)
            except OSError:
                import logging
                logging.getLogger('apps').warning('quiz audio nusxalanmadi: %s', group.audio.name, exc_info=True)
        group_map[group.id] = new_group
    for question in questions:
        new_question = Question.objects.create(
            quiz=copy, group=group_map.get(question.group_id), type=question.type, text=question.text,
            image=question.image, text_after=question.text_after, order=question.order, points=question.points,
            answer_key=question.answer_key,
        )
        Option.objects.bulk_create([
            Option(question=new_question, text=o.text, is_correct=o.is_correct, order=o.order) for o in question.options.all()
        ])
    if student_ids:
        set_audience(teacher=teacher, quiz=copy, student_ids=student_ids)
    audit.record(
        action='quiz.assign_copy', actor=teacher, target=copy,
        meta={'source_quiz_id': str(root.pk), 'course_id': str(course.pk)},
    )
    if copy.status == Quiz.Status.PUBLISHED:
        _notify_if_open(copy)
    return copy


@transaction.atomic
def delete_quiz(*, teacher: User, quiz: Quiz) -> None:
    if not _is_owner(quiz, teacher):
        raise PermissionDenied(_('Bu test sizga tegishli emas.'))
    if _used_in_exam(quiz):
        raise ValidationError({'detail': _("Bu test imtihonga biriktirilgan — o'chirib bo'lmaydi.")})
    audit.record(action='quiz.delete', actor=teacher, target=quiz, meta={'title': quiz.title, 'attempts': quiz.attempts.count()})
    quiz.delete()


ALLOWED_AUDIO_EXTENSIONS = {'.mp3', '.m4a', '.aac', '.ogg', '.wav'}
MAX_AUDIO_MB = 60

# Savol rasmi: format Pillow orqali tekshiriladi (kengaytmaga ishonilmaydi), fayl nomi formatdan qo'yiladi
_IMAGE_EXTENSIONS = {'PNG': 'png', 'JPEG': 'jpg', 'WEBP': 'webp', 'GIF': 'gif'}
MAX_QUESTION_IMAGE_MB = 5
MAX_QUESTION_IMAGE_PIXELS = 40_000_000


def create_question_image(*, teacher: User, upload) -> QuestionImage:
    """Savol rasmini yuklaydi. Rasm hali hech qaysi savolga bog'lanmagan — frontend `id`ni savol
    bilan birga yuboradi (`QuestionWriteSerializer.image`)."""
    from PIL import Image  # lazy: faqat rasm yuklashda kerak

    if upload is None:
        raise ValidationError({'file': _('Rasm fayl yuboring.')})
    if upload.size > MAX_QUESTION_IMAGE_MB * 1024 * 1024:
        raise ValidationError({'file': _("Rasm %(max)s MB dan katta bo'lmasligi kerak.") % {'max': MAX_QUESTION_IMAGE_MB}})
    try:
        with Image.open(upload) as picture:
            image_format = picture.format
            width, height = picture.size
            picture.verify()
    except Exception as exc:
        raise ValidationError({'file': _("Rasmni o'qib bo'lmadi. PNG, JPG, WEBP yoki GIF yuboring.")}) from exc
    if image_format not in _IMAGE_EXTENSIONS:
        raise ValidationError({'file': _("Rasm formati qo'llab-quvvatlanmaydi. PNG, JPG, WEBP yoki GIF yuboring.")})
    if width * height > MAX_QUESTION_IMAGE_PIXELS:
        raise ValidationError({'file': _("Rasm o'lchami juda katta.")})
    upload.seek(0)
    image = QuestionImage(owner=teacher)
    image.file.save(f'image.{_IMAGE_EXTENSIONS[image_format]}', upload, save=True)
    return image


def _owned_group(teacher: User, quiz: Quiz, group_id) -> QuestionGroup:
    if not _is_owner(quiz, teacher):
        raise PermissionDenied(_('Bu test sizga tegishli emas.'))
    try:
        return quiz.groups.get(pk=group_id)
    except (QuestionGroup.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Guruh topilmadi.'))


def set_group_audio(*, teacher: User, quiz: Quiz, group_id, upload) -> QuestionGroup:
    group = _owned_group(teacher, quiz, group_id)
    extension = Path(upload.name).suffix.lower()
    if extension not in ALLOWED_AUDIO_EXTENSIONS:
        raise ValidationError({'file': _("Audio formati qo'llab-quvvatlanmaydi: %(allowed)s.") % {
            'allowed': ', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}})
    if upload.size > MAX_AUDIO_MB * 1024 * 1024:
        raise ValidationError({'file': _("Audio %(max)s MB dan katta bo'lmasligi kerak.") % {'max': MAX_AUDIO_MB}})
    previous = group.audio.name if group.audio else ''
    group.audio.save(upload.name, upload, save=True)
    if previous and previous != group.audio.name:  # eskisi yangisi saqlangandan KEYIN o'chadi: xatoda audio yo'qolmaydi
        group.audio.storage.delete(previous)
    return group


def remove_group_audio(*, teacher: User, quiz: Quiz, group_id) -> None:
    group = _owned_group(teacher, quiz, group_id)
    if group.audio:
        group.audio.delete(save=True)


# ── Topshirish sozlamalari: vaqt, urinishlar soni, har urinishdagi savollar (2026-11-11) ─────────────────
SESSION_GRACE = timedelta(seconds=30)  # tarmoq kechikishi uchun: avto-topshirish vaqt tugashidan bir oz keyin kelishi mumkin


def _expired_sessions(quiz: Quiz, student: User):
    """Vaqti tugagan va topshirilmagan seanslar — urinish sarflangan hisoblanadi."""
    return QuizSession.objects.filter(
        quiz=quiz, student=student, attempt__isnull=True, ends_at__isnull=False, ends_at__lt=timezone.now() - SESSION_GRACE,
    )


def attempts_used(quiz: Quiz, student: User) -> int:
    return QuizAttempt.objects.filter(quiz=quiz, student=student).count() + _expired_sessions(quiz, student).count()


def attempts_left(quiz: Quiz, used: int):
    return None if not quiz.max_attempts else max(0, quiz.max_attempts - used)


def _lock_student(quiz: Quiz, student: User) -> None:
    """Bitta o'quvchining shu guruhdagi boshlash/topshirish so'rovlarini navbatga qo'yadi (chaqiruvchi atomic ichida): aks holda
    parallel so'rovlar ikkita seans ochar yoki urinishlar chegarasidan oshib ketar edi."""
    list(Enrollment.objects.select_for_update().filter(course_id=quiz.course_id, student=student).values_list('pk'))


def active_session(quiz: Quiz, student: User):
    """Boshlangan, hali topshirilmagan va vaqti tugamagan seans."""
    now = timezone.now()
    return QuizSession.objects.filter(quiz=quiz, student=student, attempt__isnull=True).filter(
        Q(ends_at__isnull=True) | Q(ends_at__gte=now - SESSION_GRACE),
    ).order_by('-started_at').first()


def shuffle_seed(quiz: Quiz, student: User, used: int) -> str:
    """Bitta urinish davomida o'zgarmaydi (sahifa yangilansa ham), yangi urinishda boshqacha: urinish raqamiga bog'liq."""
    return f'{quiz.id}:{student.id}:{used}'


def plan_questions(quiz: Quiz, student: User, used: int | None = None) -> list:
    """Shu o'quvchining shu urinishida tushadigan savollar, ko'rsatiladigan tartibda: guruhsiz testda aralashtirilgan
    (va `questions_per_attempt` bo'lsa shundan N tasi); matn/audioga bog'langan (guruhli) testda savollar o'z tartibida."""
    used = attempts_used(quiz, student) if used is None else used
    questions = list(quiz.questions.prefetch_related('options'))
    if any(q.group_id for q in questions):
        return questions
    random.Random(shuffle_seed(quiz, student, used)).shuffle(questions)
    if quiz.questions_per_attempt:
        questions = questions[:quiz.questions_per_attempt]
    return questions


def deadline_passed(quiz: Quiz, now=None) -> bool:
    """`due_at` o'tgan — test yopiq: yangi urinish boshlab ham, topshirib ham bo'lmaydi (2026-12-05)."""
    return quiz.due_at is not None and (now or timezone.now()) > quiz.due_at


def _late_session_allowed(quiz: Quiz, session, now) -> bool:
    """Muddatdan OLDIN boshlangan urinish oxirigacha yechiladi: vaqtli testda o'z taymeri tugaguncha
    (`active_session` buni tekshiradi), vaqtsiz testda faqat tarmoq kechikishi uchun `SESSION_GRACE` ichida."""
    if session is None or session.started_at > quiz.due_at:
        return False
    return session.ends_at is not None or now <= quiz.due_at + SESSION_GRACE


def is_closed(quiz: Quiz, session, now=None) -> bool:
    now = now or timezone.now()
    return deadline_passed(quiz, now) and not _late_session_allowed(quiz, session, now)


class QuizClosed(APIException):
    """400 `quiz_closed` — mijoz shu kod bo'yicha "Muddati o'tgan" holatini ko'rsatadi."""
    status_code = 400
    default_code = 'quiz_closed'
    default_detail = _("Test muddati tugagan: endi uni yechib bo'lmaydi.")


def _raise_closed():
    raise QuizClosed()


def take_state(quiz: Quiz, student: User) -> dict:
    """O'quvchi uchun: urinishlar, faol seans va savollarni ko'rsatish mumkinmi."""
    return take_states([quiz], student)[quiz.pk]


def take_states(quizzes: list, student: User) -> dict:
    """`{test_id: holat}` — ro'yxatdagi hamma test uchun ikki so'rov (har testga uchtadan so'rov o'rniga)."""
    ids = [quiz.pk for quiz in quizzes]
    finished = dict(QuizAttempt.objects.filter(quiz_id__in=ids, student=student).order_by().values_list('quiz_id').annotate(
        total=Count('pk')))
    unsubmitted: dict = {}
    for session in QuizSession.objects.filter(quiz_id__in=ids, student=student, attempt__isnull=True).order_by('-started_at'):
        unsubmitted.setdefault(session.quiz_id, []).append(session)
    return {quiz.pk: _take_state(quiz, student, finished.get(quiz.pk, 0), unsubmitted.get(quiz.pk, [])) for quiz in quizzes}


def _take_state(quiz: Quiz, student: User, finished: int, unsubmitted: list) -> dict:
    """`finished` — topshirilgan urinishlar, `unsubmitted` — topshirilmagan seanslar (yangisi birinchi). Qoida `attempts_used`
    va `active_session` bilan bir xil: vaqti (kechikish muhlati bilan) o'tgani sarflangan urinish, qolgani faol seans."""
    expired_before = timezone.now() - SESSION_GRACE
    used = finished + sum(1 for row in unsubmitted if row.ends_at is not None and row.ends_at < expired_before)
    session = next((row for row in unsubmitted if row.ends_at is None or row.ends_at >= expired_before), None)
    left = attempts_left(quiz, used)
    return {
        'used': used, 'left': left, 'session': session, 'seed': shuffle_seed(quiz, student, used),
        'needs_start': bool(quiz.time_limit_minutes) and session is None,
        'exhausted': left == 0,
        'closed': is_closed(quiz, session),
    }


@transaction.atomic
def start_quiz(*, student: User, quiz: Quiz) -> dict:
    """Testni boshlash: taymer shu paytdan serverda hisoblanadi (`ends_at`). Qayta chaqirilsa mavjud faol seansni qaytaradi."""
    if not can_attend(quiz, student):
        raise PermissionDenied(_("Bu test sizga berilmagan."))
    _lock_student(quiz, student)
    state = take_state(quiz, student)
    if state['closed']:
        _raise_closed()
    if state['exhausted']:
        raise ValidationError({'detail': _("Urinishlar tugagan: bu testni yana topshirib bo'lmaydi.")})
    session = state['session']
    if session is None:
        now = timezone.now()
        session = QuizSession.objects.create(
            quiz=quiz, student=student, started_at=now,
            ends_at=now + timedelta(minutes=quiz.time_limit_minutes) if quiz.time_limit_minutes else None,
        )
    return {
        'started_at': session.started_at, 'ends_at': session.ends_at, 'time_limit_minutes': quiz.time_limit_minutes,
        'attempts_used': state['used'], 'attempts_left': state['left'],
        'question_count': len(plan_questions(quiz, student, state['used'])),
    }


def _check_limits(*, question_count: int, has_groups: bool, time_limit_minutes=None, max_attempts=None,
                  questions_per_attempt=None) -> None:
    if time_limit_minutes is not None and not 1 <= time_limit_minutes <= 600:
        raise ValidationError({'time_limit_minutes': _("Vaqt 1 dan 600 daqiqagacha bo'lishi kerak.")})
    if max_attempts is not None and not 1 <= max_attempts <= 20:
        raise ValidationError({'max_attempts': _("Urinishlar soni 1 dan 20 gacha bo'lishi kerak.")})
    if questions_per_attempt is not None:
        if has_groups:
            raise ValidationError({'questions_per_attempt': _("Matn/audioga bog'langan testda savollar sonini cheklab bo'lmaydi.")})
        if not 1 <= questions_per_attempt <= max(question_count, 1):
            raise ValidationError({'questions_per_attempt': _("Savollar soni 1 dan testdagi savollar sonigacha bo'lishi kerak.")})


@transaction.atomic
def submit_attempt(*, student: User, quiz: Quiz, answers: list, duration_seconds=None) -> QuizAttempt:
    is_enrolled = Enrollment.objects.filter(
        course=quiz.course, student=student, status=_ENROLLED,
    ).exists()
    if not is_enrolled:
        raise PermissionDenied(_('Siz bu kursga yozilmagansiz.'))
    if not can_attend(quiz, student):
        raise PermissionDenied(_("Bu test sizga berilmagan."))
    _lock_student(quiz, student)
    used = attempts_used(quiz, student)
    if quiz.max_attempts and used >= quiz.max_attempts:
        raise ValidationError({'detail': _("Urinishlar tugagan: bu testni yana topshirib bo'lmaydi.")})
    session = active_session(quiz, student)
    if is_closed(quiz, session):
        _raise_closed()
    if quiz.time_limit_minutes and session is None:
        raise ValidationError({'detail': _("Test vaqti tugagan yoki test hali boshlanmagan — avval testni boshlang.")})

    questions = plan_questions(quiz, student, used)  # shu urinishda tushgan savollar
    allowed_ids = {q.id for q in questions}
    if session is not None and duration_seconds is None:
        duration_seconds = max(0, int((timezone.now() - session.started_at).total_seconds()))
    given_by_question = {}
    for answer in answers:
        question = answer['question']
        if question.quiz_id != quiz.id or question.id not in allowed_ids:
            raise ValidationError({'answers': _('Savol ushbu testga tegishli emas.')})
        if question.id in given_by_question:
            raise ValidationError({'answers': _("Bir savolga faqat bitta javob yuborilishi mumkin.")})
        given_by_question[question.id] = answer

    attempt = QuizAttempt.objects.create(quiz=quiz, student=student, duration_seconds=duration_seconds)
    score = 0.0
    for question in questions:
        graded = grading.grade(question, given_by_question.get(question.id, {}))
        AnswerResponse.objects.create(
            attempt=attempt, question=question,
            selected_option=(given_by_question.get(question.id, {}).get('selected_option')
                             if question.type == T.SINGLE else None),
            answer=graded.answer, given_display=graded.given_display,
            earned_points=graded.earned, is_correct=graded.earned == question.points,
        )
        score += graded.earned

    # Javobsiz qolgan savollar ham maksimal ballga qo'shiladi (adolatli ball).
    attempt.score = grading.round_points(score)
    attempt.max_score = sum(q.points for q in questions if q.type != T.ESSAY)  # insho avtomatik baholanmaydi
    attempt.save(update_fields=['score', 'max_score'])
    if session is not None:
        session.attempt = attempt
        session.save(update_fields=['attempt', 'updated_at'])
    return attempt


def group_avg_percentage(quiz) -> float | None:
    """Guruh o'rtachasi: har urinishning foizi (ball / maksimum) o'rtachasi; urinish yo'q bo'lsa None."""
    from django.db.models import Avg, ExpressionWrapper, F, FloatField

    value = quiz.attempts.filter(max_score__gt=0).aggregate(
        avg=Avg(ExpressionWrapper(F('score') * 100.0 / F('max_score'), output_field=FloatField())),
    )['avg']
    return round(value, 1) if value is not None else None


def share_results(*, teacher, quiz, to: str = 'group_chat', parents: bool = False) -> dict:
    """Test natijalarini (har o'quvchining eng yaxshi urinishi) guruh chatiga yuboradi; `parents` — ota-onalarga ham bildirishnoma."""
    from apps.accounts.models import ParentChildLink
    from apps.chat import services as chat_services
    from apps.notifications.services import send_event

    if quiz.course_id is None:
        raise ValidationError({'detail': _("Test guruhga biriktirilmagan: natijani ulashib bo'lmaydi.")})
    if quiz.course.teacher_id != teacher.id and teacher.role not in ('admin', 'super_admin'):
        raise PermissionDenied(_('Bu test sizga tegishli emas.'))
    if to != 'group_chat':
        raise ValidationError({'to': _("Hozircha faqat 'group_chat'.")})
    best = {}
    for attempt in quiz.attempts.filter(max_score__gt=0).select_related('student'):
        percent = attempt.score * 100 / attempt.max_score
        if attempt.student_id not in best or percent > best[attempt.student_id][1]:
            best[attempt.student_id] = (attempt.student, percent, attempt.score, attempt.max_score)
    if not best:
        raise ValidationError({'detail': _("Hali hech kim bu testni topshirmagan.")})
    rows = sorted(best.values(), key=lambda row: (-row[1], (row[0].get_full_name() or row[0].username).lower()))
    name = display_name(quiz.title, quiz.topic)
    lines = [f'📊 «{name}» natijalari']
    lines += [
        f"{index}. {student.get_full_name() or student.username} — {score:g}/{max_score:g} ({percent:.0f}%)"
        for index, (student, percent, score, max_score) in enumerate(rows, 1)
    ]
    text = '\n'.join(lines)[:3500]
    room = chat_services.ensure_course_room(quiz.course)
    message = chat_services.send_message(user=teacher, room_id=room.id, text=text)
    notified = 0
    if parents:
        recipients = list(User.objects.filter(
            is_active=True, child_links__student_id__in=list(best), child_links__status=ParentChildLink.Status.APPROVED,
        ).distinct())
        send_event(
            sender=teacher, recipients=recipients, kind='quiz_result', link_type='quiz', link_id=str(quiz.id),
            description=lambda: _("«%(title)s» test natijalari e'lon qilindi.") % {'title': name},
        )
        notified = len(recipients)
    return {'ok': True, 'message_id': str(message.id), 'students': len(rows), 'parents_notified': notified}


def build_from_bank(*, teacher, topic: str, count: int = 10, course=None, title: str = '') -> Quiz:
    """O'qituvchining savollar bankidan (avvalgi AI testlaridan) mavzu bo'yicha yangi QORALAMA test yig'adi — AI chaqirilmaydi."""
    import re

    from django.db.models import Q

    from .models import BankQuestion

    topic, title = limited_text(topic, 'topic', 200), limited_text(title, 'title', 200)
    if not topic:
        raise ValidationError({'topic': _('Mavzuni yozing.')})
    try:
        count = max(1, min(int(count or 10), 50))
    except (TypeError, ValueError):
        raise ValidationError({'count': _("Son bo'lishi kerak.")}) from None
    words = [word for word in re.split(r'\s+', topic) if len(word) >= 3] or [topic]
    match = Q()
    for word in words:
        match |= Q(text__icontains=word) | Q(exam_key__icontains=word) | Q(subject__icontains=word)
    picked = list(BankQuestion.objects.filter(teacher=teacher).filter(match).order_by('?')[:count])
    if not picked:
        raise ValidationError({'detail': _("Bankda bu mavzuga mos savol topilmadi.")})
    questions = [dict(row.payload) for row in picked if row.payload]
    return create_quiz(
        teacher=teacher, topic=topic, questions=questions, course=course, subject=course.subject if course else 'other',
        title=title or free_name(teacher, f'{topic} — bankdan'), status=Quiz.Status.DRAFT,
    )
