"""Materialdan AI bilan test yaratish — ishlar va ularni yurgizish.

Ikki yo'l:
  * IMTIHON QOIDALARI bo'yicha (asosiy, `standard` bo'sh): o'qituvchi material bilan birga imtihon qoidalari
    hujjatini/matnini yuklaydi (yoki yuklamaydi — u holda oddiy variantli test). Generator `ai_exam` + `llm`
    (OpenAI-mos API) — butun ish bitta cron qadamida bajariladi (`_run_engine`).
  * Test-creator (eski, `standard` berilgan): quyidagi bosqichli oqim.

Test-creator oqimi:
  1. `create_job` — o'qituvchi fayl yuklaydi, ish `queued` bo'ladi (HTTP so'rov darhol qaytadi).
  2. `sync_jobs` (cron, `sync_ai_quizzes` buyrug'i) ishni bosqichma-bosqich olib boradi:
       queued -> materialni xizmatga yuboradi, tahlil boshlanadi        -> processing
       processing -> tahlil tugaguncha kutadi; tugasa darhol:            -> generating
       generating -> reja + savollar + eksport -> `draft` test            -> done
  3. Natija `draft` test (o'quvchiga ko'rinmaydi); o'qituvchi tahrirlab e'lon qiladi.

Xato bo'lsa (xizmat o'chiq, material o'qilmadi, vaqt tugadi) ish `failed` bo'ladi va sababi
`error` maydonida o'qituvchiga ko'rsatiladi; platformaning qolgan qismi ishlayveradi.
"""
import io
import logging
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.core.limits import limited_text
from apps.core.text import clean_text

from . import ai_exam, ai_usage, bank, llm, material_text, services, tc_client, test_creator_import
from .models import AiQuizJob, Quiz

logger = logging.getLogger('apps')

MAX_SOURCE_MB = 20
MAX_SOURCE_FILES = 5
MAX_SOURCE_TOTAL_MB = 40
MAX_PASTED_MATERIAL = 120000
MAX_RULES_MB = 5
MAX_RULES_TEXT = 30000
MIN_QUESTIONS, MAX_QUESTIONS = 5, 60
MAX_ACTIVE_PER_TEACHER = 3
MAX_PER_DAY = 0  # 0 = kunlik cheklov yo'q (2026-11-23, egasi qarori); bir vaqtda faqat MAX_ACTIVE_PER_TEACHER ta ish ishlaydi
_BATCH = 5  # bir siklda har xizmat uchun ko'pi bilan nechta ish
# Savollar yaratish (Gemini) muvaffaqiyatsiz bo'lsa: ko'pi bilan shuncha urinish, urinishlar orasida pauza.
# (Tashqi xizmat sababni aytmaydi, odatda Gemini'ning kunlik limiti tugagan bo'ladi — cheksiz urinish limitni yeydi.)
MAX_GENERATE_ATTEMPTS = 3
GENERATE_RETRY_PAUSE = timedelta(minutes=2)
PROCESSING_MAX = timedelta(minutes=15)  # materialni tahlil qilish odatda 1 daqiqadan kam davom etadi
GENERATE_FAILED_MESSAGE = (
    "AI savollarni yarata olmadi (ehtimol AI xizmatining kunlik limiti tugagan). Birozdan keyin qayta urinib ko'ring."
)


def _check_file(upload, field: str, max_mb: int) -> None:
    ext = Path(upload.name or '').suffix.lower()
    if ext not in tc_client.ALLOWED_EXTENSIONS:
        raise ValidationError({field: _("Fayl turi qo'llab-quvvatlanmaydi. Ruxsat: %(types)s.") % {
            'types': ', '.join(sorted(tc_client.ALLOWED_EXTENSIONS)),
        }})
    if upload.size > max_mb * 1024 * 1024:
        raise ValidationError({field: _('Fayl %(size).1f MB; chegara %(max_mb)s MB.') % {
            'size': upload.size / 1024 / 1024, 'max_mb': max_mb,
        }})


def _stash_material(uploads: list) -> list:
    """Fayllarni tez tekshiradi (tur, hajm, soni) va vaqtincha saqlaydi. Matnni O'QIMAYDI: katta PDF'ni
    o'qish uzoq davom etadi va so'rovni qotirib qo'yardi — u fonda (`_run_engine`) bajariladi."""
    if len(uploads) > MAX_SOURCE_FILES:
        raise ValidationError({'file': _("Bir vaqtda ko'pi bilan %(n)s ta fayl yuklash mumkin.") % {'n': MAX_SOURCE_FILES}})
    if sum(u.size for u in uploads) > MAX_SOURCE_TOTAL_MB * 1024 * 1024:
        raise ValidationError({'file': _("Fayllar umumiy hajmi %(max)s MB dan oshmasligi kerak.") % {'max': MAX_SOURCE_TOTAL_MB}})
    for upload in uploads:
        _check_file(upload, 'file', MAX_SOURCE_MB)
    stored = []
    for upload in uploads:
        path = default_storage.save(
            f'ai_quiz_sources/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{Path(upload.name).suffix.lower()}', upload)
        stored.append({'path': path, 'name': upload.name})
    return stored


def _read_stored(entry: dict) -> str:
    try:
        with default_storage.open(entry['path'], 'rb') as handle:
            return material_text.extract_text(handle.read(), entry['name'])
    except FileNotFoundError as exc:
        raise material_text.MaterialError(f"«{entry['name']}» fayli topilmadi. Qayta yuklang.") from exc


def mini_test_material(quiz, questions) -> str:
    """Mini-test uchun manba matn: o'quvchilar ko'p xato qilgan savollar (to'g'ri javoblari bilan) — AI shu mavzularni
    mustahkamlovchi YANGI savollar yozadi (aynan o'sha savollarni takrorlamaydi)."""
    lines = [
        f"Test: «{quiz.title or quiz.topic}». O'quvchilar quyidagi savollarda ko'p xato qilishdi. Shu mavzularni mustahkamlovchi "
        "yangi savollar yozing (bu savollarning o'zini takrorlamang):", '',
    ]
    for index, question in enumerate(questions, 1):
        lines.append(f'{index}. {" ".join(question.text.split())}')
        for option in question.options.all():
            lines.append(f"   {'✓' if option.is_correct else '-'} {option.text}")
    return '\n'.join(lines)[:MAX_PASTED_MATERIAL]


def create_job(*, teacher: User, uploads: list = (), course, subject: str, topic: str, title: str, standard: str = '',
               question_count: int, rules_upload=None, rules_text: str = '', material_text_value: str = '',
               exam_name: str = '', language: str = '') -> AiQuizJob:
    standard = standard or ''
    if language and language not in AiQuizJob.Language.values:
        raise ValidationError({'language': _("Til uz, uz_cyrl, ru yoki en bo'lishi kerak.")})
    uploads = [u for u in (uploads or []) if u is not None]
    if standard:
        if not tc_client.enabled():
            raise ValidationError({'detail': _("AI bilan test yaratish hozir o'chirilgan. Testni qo'lda yarating yoki import qiling.")})
        if len(uploads) != 1:
            raise ValidationError({'file': _('Material fayli majburiy (bitta fayl).')})
        _check_file(uploads[0], 'file', MAX_SOURCE_MB)
        source_text, source_names = '', [uploads[0].name]
    elif not llm.enabled():
        raise ValidationError({'detail': _("AI bilan test yaratish hozir o'chirilgan (AI kaliti sozlanmagan). Testni qo'lda yarating yoki import qiling.")})
    else:
        # Material ixtiyoriy: bo'sh bo'lsa AI mavzu va qoidalar bo'yicha matnni o'zi yozadi
        pasted = clean_text(material_text_value, 'material_text')
        if len(pasted) > MAX_PASTED_MATERIAL:
            raise ValidationError({'material_text': _("Matn juda uzun (%(max)s belgigacha).") % {'max': MAX_PASTED_MATERIAL}})
        source_text, source_names = pasted, [u.name for u in uploads]
    if rules_upload is not None:
        _check_file(rules_upload, 'rules_file', MAX_RULES_MB)
    rules_text = clean_text(rules_text, 'rules_text')
    if len(rules_text) > MAX_RULES_TEXT:
        raise ValidationError({'rules_text': _('Qoidalar matni juda uzun (%(max)s belgigacha).') % {'max': MAX_RULES_TEXT}})
    topic_auto = False
    topic = clean_text(topic, 'topic')
    if not topic:
        # Mavzu ixtiyoriy, lekin material ham bo'lmasa AI nima haqida yozishini bilmaydi
        shown = Path(uploads[0].name).stem.replace('_', ' ').replace('-', ' ').strip() if uploads else \
            next((line.strip() for line in (material_text_value or '').splitlines() if line.strip()), '')
        if not shown or standard:
            raise ValidationError({'topic': _("Mavzu yozing yoki material (fayl yoki matn) qo'shing.")})
        topic, topic_auto = shown[:200], True
    has_format = bool(exam_name.strip() or rules_text or rules_upload is not None)
    if question_count == 0 and not has_format:
        question_count = 20  # imtihon ko'rsatilmasa 'avto' ma'nosiz: oddiy testning standart soni
    if question_count != 0 and not MIN_QUESTIONS <= question_count <= MAX_QUESTIONS:
        raise ValidationError({'question_count': _('Savollar soni %(min)s dan %(max)s gacha bo\'lishi kerak.') % {
            'min': MIN_QUESTIONS, 'max': MAX_QUESTIONS,
        }})
    if course is None:
        pass  # guruh ham, fan ham ixtiyoriy
    else:
        if course.teacher_id != teacher.id:
            raise PermissionDenied(_('Bu kurs sizga tegishli emas.'))
        subject = course.subject

    if clean_text(title, 'title') or not topic_auto:  # nom oldindan ma'lum bo'lsa — band nomga AI pul sarflamasin
        services.ensure_unique_name(teacher=teacher, title=title, topic=topic)
    mine = AiQuizJob.objects.filter(teacher=teacher)
    if mine.filter(status__in=AiQuizJob.ACTIVE_STATUSES).count() >= MAX_ACTIVE_PER_TEACHER:
        raise ValidationError({'detail': _("Sizda %(n)s ta test hali yaratilmoqda. Tugashini kuting.") % {
            'n': MAX_ACTIVE_PER_TEACHER,
        }})
    if MAX_PER_DAY and mine.filter(created_at__gte=timezone.now() - timedelta(days=1)).count() >= MAX_PER_DAY:
        raise ValidationError({'detail': _("Bir kunda %(n)s tadan ko'p AI test yaratib bo'lmaydi.") % {'n': MAX_PER_DAY}})

    source_paths = [] if standard else _stash_material(uploads)
    return AiQuizJob.objects.create(
        teacher=teacher, course=course, subject=subject, topic=topic, topic_auto=topic_auto, title=title.strip(),
        standard=standard, question_count=question_count, language=language or '',
        source_file=uploads[0] if standard else None, source_name=', '.join(source_names)[:255],
        source_text=source_text, source_paths=source_paths, exam_name=limited_text(exam_name, 'exam_name', 120),
        rules_file=rules_upload, rules_name=(rules_upload.name or '') if rules_upload is not None else '',
        rules_text=rules_text,
    )


# ─── Yurgizuvchi (cron) ────────────────────────────────────────────────────


def _fail(job: AiQuizJob, message: str) -> None:
    job.status = AiQuizJob.Status.FAILED
    job.error = message[:1000]
    job.save(update_fields=['status', 'error', 'updated_at'])
    _release_source(job)
    _notify(job, ok=False)


def _delete_stored(path: str) -> None:
    try:
        default_storage.delete(path)
    except Exception:  # noqa: BLE001
        logger.warning("AI test: vaqtincha fayl o'chirilmadi (%s)", path, exc_info=True)


def _attach_audio(quiz: Quiz, groups: list) -> bool:
    """Listening bo'limlarining tayyor audiosini test guruhlariga biriktiradi (vaqtincha fayl o'chiriladi).
    Biriktirib bo'lmasa test baribir saqlanadi — o'qituvchi audioni qo'lda yuklashi mumkin. `False` — biror audio
    biriktirilmadi: bunday test o'quvchiga e'lon qilinmaydi."""
    attached = True
    for data, group in zip(groups, quiz.groups.order_by('order')):
        path = data.get('audio_path')
        if not path:
            continue
        try:
            with default_storage.open(path, 'rb') as handle:
                group.audio.save('listening.mp3', File(handle), save=True)
        except Exception:  # noqa: BLE001
            attached = False
            logger.warning('AI test: audio guruhga biriktirilmadi', exc_info=True)
        finally:
            _delete_stored(path)
    return attached


def _release_source(job: AiQuizJob) -> None:
    """Yuklangan material va qoidalar fayli kerak bo'lmagach diskdan o'chiriladi."""
    state = job.plan if isinstance(job.plan, dict) else {}
    for section in (state.get('sections') or {}).values():  # tugamay qolgan ishning Listening audiolari ham
        if isinstance(section, dict) and section.get('audio_path'):
            _delete_stored(section['audio_path'])
    changed = []
    for field in ('source_file', 'rules_file'):
        stored = getattr(job, field)
        if stored:
            try:
                stored.delete(save=False)
            except Exception:  # noqa: BLE001
                logger.warning("AI test: yuklangan fayl o'chirilmadi", exc_info=True)
            setattr(job, field, None)
            changed.append(field)
    for entry in job.source_paths or []:
        try:
            default_storage.delete(entry['path'])
        except Exception:  # noqa: BLE001
            logger.warning("AI test: yuklangan fayl o'chirilmadi", exc_info=True)
    if job.source_paths:
        job.source_paths = []
        changed.append('source_paths')
    if changed:
        job.save(update_fields=changed + ['updated_at'])


def _publish_for_group(job: AiQuizJob, quiz: Quiz) -> bool:
    """Guruh tanlangan bo'lsa test tayyor bo'lishi bilan e'lon qilinadi (o'quvchiga ko'rinadi va xabar boradi).
    Savollarda to'g'ri javob yetishmasa — qoralama qoladi (o'qituvchi to'ldirib e'lon qiladi)."""
    if job.course_id is None:
        return False
    try:
        services.publish_quiz(teacher=job.teacher, quiz=quiz)
    except ValidationError:
        return False
    return True


def _deliver(job: AiQuizJob, quiz: Quiz, groups=()) -> None:
    """Test yaratilib, ish `DONE` bo'lgandan keyingi qadamlar: audio, e'lon, xabar. Biri yiqilsa ham ish "muvaffaqiyatsiz"
    deb belgilanmaydi — test allaqachon bor, o'qituvchi uni qoralamadan davom ettiradi."""
    published, silent = False, False
    try:
        silent = not _attach_audio(quiz, groups)
        if not silent:  # audiosiz Listening testi o'quvchiga ochilmasin
            published = _publish_for_group(job, quiz)
        _release_source(job)
    except Exception:  # noqa: BLE001
        logger.exception("AI test tayyor, lekin yakuniy qadam bajarilmadi (%s)", job.pk)
    _notify(job, ok=True, published=published, silent=silent)


def _notify(job: AiQuizJob, *, ok: bool, published: bool = False, silent: bool = False) -> None:
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    if ok and silent:
        text = (lambda: _("«%(topic)s» uchun AI test tayyor, lekin Listening audiosi biriktirilmadi — qoralama sifatida saqlandi. Audioni yuklab, keyin e'lon qiling.") % {'topic': job.topic})
        link_type, link_id = 'quiz', str(job.quiz_id)
    elif ok and published:
        text = lambda: _("«%(topic)s» uchun AI test tayyor va guruhga e'lon qilindi — o'quvchilar ko'ra oladi.") % {'topic': job.topic}
        link_type, link_id = 'quiz', str(job.quiz_id)
    elif ok:
        text = lambda: _("«%(topic)s» uchun AI test tayyor — qoralama sifatida saqlandi. Ko'rib chiqing va e'lon qiling.") % {'topic': job.topic}
        link_type, link_id = 'quiz', str(job.quiz_id)
    else:
        text = lambda: _('«%(topic)s» uchun AI test yaratilmadi: %(error)s') % {'topic': job.topic, 'error': job.error}
        link_type, link_id = '', ''
    try:
        send_notification(
            sender=job.teacher, description=text, target_type=Notification.Target.USER, user_id=job.teacher_id,
            link_type=link_type, link_id=link_id, kind='ai_quiz_ready' if ok else 'ai_quiz_failed',
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logger.warning('AI test bildirishnomasi yuborilmadi', exc_info=True)


def _start(job: AiQuizJob) -> None:
    content = job.source_file.read()
    job.source_file.close()
    job.tc_document_id = tc_client.upload_document(
        filename=job.source_name or Path(job.source_file.name).name, content=content,
        course_subject=job.subject, title=job.title or job.topic,
    )
    job.status = AiQuizJob.Status.PROCESSING
    job.save(update_fields=['tc_document_id', 'status', 'updated_at'])


def _check_processing(job: AiQuizJob) -> bool:
    """True — tahlil tugadi, savollar yaratishga o'tish mumkin."""
    status = tc_client.document_status(job.tc_document_id)
    extraction = status.get('extraction_status')
    if extraction == 'failed':
        raise tc_client.TestCreatorError(
            status.get('error_message') or "Materialni tahlil qilib bo'lmadi.", permanent=True,
        )
    return extraction == 'done'


def _generate(job: AiQuizJob) -> None:
    """Test yaratishni boshlaydi (bir marta) va tayyor bo'lguncha har siklda holatini so'raydi.
    Xizmat testni fonda yig'adi (bir necha daqiqa) — so'rov ichida kutmaymiz."""
    state = job.plan if isinstance(job.plan, dict) else {}
    if job.status != AiQuizJob.Status.GENERATING:
        job.status = AiQuizJob.Status.GENERATING  # xato bo'lsa urinishlar hisobi va pauza shu holatga bog'liq
        job.save(update_fields=['status', 'updated_at'])
    if not state.get('tc_test_id'):
        state['tc_test_id'] = tc_client.start_generation(
            document_id=job.tc_document_id, standard=job.standard, title=job.title or job.topic,
            count=job.question_count, language=job.language,
        )
        job.plan = state
        job.save(update_fields=['plan', 'updated_at'])
    status = tc_client.test_status(state['tc_test_id'])
    outcome = status.get('status')
    if outcome == 'generating':
        return  # hali yig'ilmoqda — keyingi siklda yana so'raymiz
    if outcome == 'failed':
        raise tc_client.TestCreatorError(
            status.get('error_message') or "Test-creator testni yarata olmadi.", permanent=True,
        )
    if outcome not in ('ready', 'partial'):
        raise tc_client.TestCreatorError(f"Test-creator kutilmagan holat qaytardi: {outcome!r}.")
    raw = tc_client.export_json(state['tc_test_id'])
    try:
        preview = test_creator_import.parse_test_creator_json(io.BytesIO(raw))
    except Exception as exc:  # noqa: BLE001
        raise tc_client.TestCreatorError(f"Xizmat javobini o'qib bo'lmadi: {exc}", permanent=True) from exc
    if not preview['questions']:
        raise tc_client.TestCreatorError(
            "Material asosida birorta ham savol yaratilmadi. Boshqa (to'liqroq) material bilan urinib ko'ring.",
            permanent=True,
        )
    with transaction.atomic():
        quiz = services.save_imported_quiz(
            teacher=job.teacher, preview=preview, topic=job.topic, course=job.course,
            subject=job.subject, title=_quiz_title(job, preview.get('title', '')), check_name=False,
        )
        job.quiz = quiz
        job.warnings = preview.get('warnings', [])
        if outcome == 'partial':  # so'ralganidan kam savol chiqdi — o'qituvchi bilsin
            job.summary = f"{len(preview['questions'])} savol (so'ralgan {job.question_count} tadan kam: materialda yetarli mavzu yo'q)"[:300]
        job.status = AiQuizJob.Status.DONE
        job.error = ''
        job.save(update_fields=['quiz', 'warnings', 'summary', 'status', 'error', 'updated_at'])
    _deliver(job, quiz)


def _quiz_title(job: AiQuizJob, suggested: str) -> str:
    """O'qituvchi nom yozmagan bo'lsa AI nomi (odatda imtihon nomi, masalan "IELTS Reading") hamma testda bir xil chiqadi:
    band bo'lsa raqam qo'shiladi. Mavzuning o'zi yetarli bo'lsa `title` bo'sh qoladi."""
    base = (job.title or suggested or '').strip()
    name = services.free_name(job.teacher, base or job.topic)
    return name if base or name != job.topic else ''


def _read(stored, name: str, limit: int) -> str:
    stored.open('rb')
    try:
        return material_text.extract_text(stored.read(), name, max_chars=limit)
    finally:
        stored.close()


def _run_engine(job: AiQuizJob) -> None:
    """Imtihon qoidalari bo'yicha butun testni tuzadi (reja -> bo'limlar -> qoralama test).
    Tayyor bo'limlar `job.plan` da saqlanadi: xato bo'lsa keyingi urinish qolgan joyidan davom etadi."""
    job.status = AiQuizJob.Status.GENERATING
    job.save(update_fields=['status', 'updated_at'])

    rules = job.rules_text
    if job.rules_file:
        rules = _read(job.rules_file, job.rules_name, settings.AI_EXAM_RULES_CHARS) + '\n\n' + rules

    state = job.plan if isinstance(job.plan, dict) else {}
    if 'material' not in state:
        # Fayllarni FONDA o'qiymiz (bir marta); natija saqlanadi, qayta urinishda qayta o'qilmaydi
        named = [(entry['name'], _read_stored(entry)) for entry in job.source_paths or []]
        if job.source_text.strip():
            named.append((str(_("Qo'yilgan matn")), job.source_text.strip()))
        # Katta material (kitob) sig'masa mavzuga oid qismlar olinadi; mavzu yozilmagan bo'lsa — boshidan
        state['material'] = material_text.combine_texts(
            named, settings.AI_EXAM_MATERIAL_CHARS, topic='' if job.topic_auto else job.topic)
        job.plan = state
        job.save(update_fields=['plan', 'updated_at'])
    material = state['material']
    plan = state.get('plan')
    if not plan:
        language = job.language or ai_exam.resolve_language(
            subject=job.subject, exam_name=job.exam_name, rules=rules, material=material)
        plan = ai_exam.plan_exam(
            rules, target_total=job.question_count, topic='' if job.topic_auto else job.topic,
            exam_name=job.exam_name, material=material,
            language=language)
        if language:  # tanlangan (yoki avtomatik o'zbekcha) til — reja/material tilidan ustun
            plan['language'] = ai_exam.LANGUAGE_NAMES[language]
        elif plan['language'] == 'auto' and not material.strip():
            # Material yo'q — "material tili" ma'nosiz (ko'rsatmalar inglizcha, AI inglizcha yozib yuborardi).
            # Platforma o'zbek o'qituvchilari uchun: til aytilmagan bo'lsa o'zbekcha (lotin)
            plan['language'] = ai_exam.LANGUAGE_NAMES['uz']
        state = {'material': material, 'plan': plan, 'sections': {}}
        job.plan = state
        job.save(update_fields=['plan', 'updated_at'])
    sections = state.setdefault('sections', {})

    avoid, known = [], bank.recent_texts(job)
    for index in range(len(plan['sections'])):
        key = str(index)
        if key not in sections:
            partial = state.setdefault('partial', {})

            def save_progress(acc, key=key):  # har AI so'rovidan keyin: xato bo'lsa keyingi urinish shu joydan davom etadi
                partial[key] = acc
                job.plan = state
                job.save(update_fields=['plan', 'updated_at'])

            sections[key] = ai_exam.generate_section(
                plan, index, material, avoid_topics=avoid, topic='' if job.topic_auto else job.topic,
                avoid_questions=known, resume=partial.get(key), progress=save_progress)
            partial.pop(key, None)
            job.plan = state
            job.save(update_fields=['plan', 'updated_at'])
        done = sections[key]
        avoid.append(done['title'] or done['passage'][:80])

    groups, questions, summary = ai_exam.assemble(plan, [sections[str(i)] for i in range(len(plan['sections']))])
    if not questions:
        raise tc_client.TestCreatorError(
            "Material va qoidalar asosida birorta ham yaroqli savol chiqmadi. Boshqa (to'liqroq) material bilan "
            "urinib ko'ring.", permanent=True,
        )
    with transaction.atomic():
        quiz = services.create_quiz(
            teacher=job.teacher, topic=job.topic, course=job.course, subject=job.subject,
            title=_quiz_title(job, plan.get('exam_name', '')), questions=questions, groups=groups,
            status=Quiz.Status.DRAFT, check_name=False,
        )
        job.quiz = quiz
        job.summary = summary[:300]
        job.status = AiQuizJob.Status.DONE
        job.error = ''
        job.save(update_fields=['quiz', 'summary', 'status', 'error', 'updated_at'])
    bank.remember(job, plan, sections)  # o'z xatosini o'zi ushlaydi
    _deliver(job, quiz, groups)


def _advance(job: AiQuizJob) -> None:
    if not job.standard:
        _run_engine(job)
        return
    if job.status == AiQuizJob.Status.QUEUED:
        _start(job)
    if job.status == AiQuizJob.Status.PROCESSING and _check_processing(job):
        _generate(job)
    elif job.status == AiQuizJob.Status.GENERATING:
        _generate(job)  # cron yarim yo'lda to'xtagan bo'lsa — qaytadan


def _expired_reason(job: AiQuizJob, now, give_up) -> str:
    """Ish juda uzoq tursa (xizmat so'rovga javob bermasa ham) — sababli xato bilan yopiladi.
    Aks holda qotib qolgan ish ro'yxatda abadiy "aylanib" turardi."""
    if job.status == AiQuizJob.Status.PROCESSING and job.updated_at < now - PROCESSING_MAX:
        return ("Material tahlili tugamadi (xizmat javob bermadi yoki qayta ishga tushgan). "
                "Qayta urinib ko'ring.")
    if job.created_at < give_up:
        return f"Vaqt tugadi: ish {settings.TEST_CREATOR_GIVE_UP_MINUTES} daqiqada tugamadi. Qayta urinib ko'ring."
    return ''


def sync_jobs() -> dict:
    """Faol ishlarni bir qadam oldinga suradi. Qaytaradi: {'done': n, 'failed': n, 'waiting': n}."""
    result = {'done': 0, 'failed': 0, 'waiting': 0}
    engine_ok, bank_ok = llm.enabled(), tc_client.enabled()
    now = timezone.now()
    give_up = now - timedelta(minutes=settings.TEST_CREATOR_GIVE_UP_MINUTES)
    # Ikki xizmatning navbati alohida: bittasi band yoki o'chiq bo'lsa, uni kutayotgan eski ishlar ikkinchisinikini to'sib qo'ymaydi
    active = AiQuizJob.objects.filter(status__in=AiQuizJob.ACTIVE_STATUSES).select_related('teacher', 'course').order_by('created_at')
    jobs = [*active.filter(standard='')[:_BATCH], *active.exclude(standard='')[:_BATCH]]
    for job in jobs:
        reason = _expired_reason(job, now, give_up)
        if reason:
            logger.warning('AI test ishi muddati tugadi (%s): %s', job.pk, reason)
            _fail(job, reason)
            result['failed'] += 1
            continue
        if (job.standard and not bank_ok) or (not job.standard and not engine_ok):
            result['waiting'] += 1  # tegishli xizmat sozlanmagan
            continue
        if (job.status == AiQuizJob.Status.GENERATING and job.attempts
                and job.updated_at > timezone.now() - GENERATE_RETRY_PAUSE):
            result['waiting'] += 1  # oxirgi muvaffaqiyatsiz urinishdan keyin pauza
            continue
        try:
            with ai_usage.usage_scope(job.teacher, 'quiz', job.pk):  # sarf o'qituvchi hisobiga (oylik chegara)
                _advance(job)
        except tc_client.TestCreatorError as exc:
            if job.status == AiQuizJob.Status.GENERATING and not exc.permanent:
                job.attempts += 1
                job.save(update_fields=['attempts', 'updated_at'])
            if exc.permanent or job.created_at < give_up:
                logger.warning('AI test ishi xato (%s): %s', job.pk, exc)
                _fail(job, str(exc) if exc.permanent else f"Vaqt tugadi: {exc}")
            elif job.attempts >= MAX_GENERATE_ATTEMPTS:
                logger.warning("AI test ishi %s urinishdan keyin to'xtatildi (%s): %s", job.attempts, job.pk, exc)
                _fail(job, f'{GENERATE_FAILED_MESSAGE} ({str(exc)[:200]})')
            else:
                logger.info('AI test ishi vaqtincha kutmoqda (%s): %s', job.pk, exc)
        except Exception as exc:  # noqa: BLE001 — bitta ish butun siklni to'xtatmasin
            logger.exception('AI test ishi kutilmagan xato (%s)', job.pk)
            _fail(job, f'Kutilmagan xato: {exc}')
        job.refresh_from_db()
        key = 'done' if job.status == AiQuizJob.Status.DONE else 'failed' if job.status == AiQuizJob.Status.FAILED else 'waiting'
        result[key] += 1
    return result
