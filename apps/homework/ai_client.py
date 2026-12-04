"""Tashqi "AI-home-checker" xizmati (RJalol/AI-home-checker-multi-model-qwen-gemini-) bilan ishlash.

Bu — bizning backend ichidagi AI EMAS: alohida Docker xizmati (`deploy/ai-home-checker/`), uni biz faqat HTTP orqali
chaqiramiz. Baholash prompt'lari, fan profillari va modellar — xizmatning o'zida; bizda faqat integratsiya:
topshiriqni xizmat kutadigan shaklga keltirish (bitta fayl) va natijani olib kelish.
Xizmat sozlanmagan (`HOMEWORK_AI_URL` bo'sh) yoki ishlamay qolsa, uy vazifasi to'g'ridan-to'g'ri o'qituvchiga baholash
uchun tushadi — AI bo'lmasa ham tizim ishlayveradi.

Xizmat API'si (uning README/api.py'sidan):
  POST /submissions       — fayl + vazifa sharti yuboradi, darhol `pending_ai` holatda id qaytaradi
  GET  /submissions/{id}  — holat: pending_ai | pending_review | approved | grading_failed,
                            `ai_result` — baholash JSON'i (overall_score, grade, questions[], summary)
Autentifikatsiya: `X-Internal-Api-Key` (butun API) + `X-Organization-Api-Key` (bizning tashkilot).
Xizmat bitta fayl qabul qiladi (PDF, rasm, DOCX yoki audio), shuning uchun matnli javob, savolli vazifa javoblari va
bir nechta fayl bitta hujjatga yig'iladi (`build_upload`).
"""
import hashlib
import io
import logging
import re
from html import unescape
from pathlib import Path

import requests
from django.conf import settings

from apps.quizzes import material_text

from . import images as hw_images, questions as hw_questions

logger = logging.getLogger('apps')

MAX_FILES_IN_PDF = 10          # bir nechta fayl bitta PDFga yig'iladi: eng ko'pi bilan shuncha rasm/sahifa
MAX_PDF_PAGES = 40
TASK_CHARS = 8000              # vazifa sharti matni (xizmat chegarasi 20000)
_LANGUAGES = {'ru': 'Russian', 'en': 'English'}  # xizmatning standart tili — o'zbekcha; boshqasini ko'rsatma bilan so'raymiz
_XML_BAD = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f]')  # Word faylida bo'lishi mumkin bo'lmagan boshqaruv belgilari
_IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.webp'}

# Bizning Course.Subject kodi -> (xizmatdagi subject_key, maxsus fan nomi, til kaliti).
# Xizmat standart fanlari: math, physics, chemistry, biology, computer_science,
# essay, history, general; tillar: english, russian, turkish.
_SUBJECT_MAP = {
    'math': ('math', '', ''),
    'physics': ('physics', '', ''),
    'astronomy': ('physics', '', ''),
    'chemistry': ('chemistry', '', ''),
    'biology': ('biology', '', ''),
    'ecology': ('biology', '', ''),
    'computer_science': ('computer_science', '', ''),
    'history': ('history', '', ''),
    'literature': ('essay', '', ''),
    'geography': ('general', 'Geography', ''),
    'civics': ('general', 'Civics', ''),
    'economics': ('general', 'Economics', ''),
    'music': ('general', 'Music', ''),
    'art': ('general', 'Art', ''),
    'physical_education': ('general', 'Physical Education', ''),
    'technology': ('general', 'Technology', ''),
    'chess': ('general', 'Chess', ''),
    'english': ('general', 'English', 'english'),
    'russian': ('general', 'Russian', 'russian'),
    'turkish': ('general', 'Turkish', 'turkish'),
    'german': ('general', 'German', ''),
    'french': ('general', 'French', ''),
    'arabic': ('general', 'Arabic', ''),
    'chinese': ('general', 'Chinese', ''),
    'korean': ('general', 'Korean', ''),
    'japanese': ('general', 'Japanese', ''),
    'other': ('general', 'General', ''),
}
_SUPPORTED_LANGUAGE_KEYS = {'english', 'russian', 'turkish'}


class AIServiceError(Exception):
    pass


def enabled() -> bool:
    return bool(getattr(settings, 'HOMEWORK_AI_URL', '')) and bool(getattr(settings, 'HOMEWORK_AI_ORG_KEY', ''))


def subject_fields(course_subject: str, skill_key: str) -> dict:
    """Kurs fani + vazifa ko'nikmasi -> xizmatga yuboriladigan fan/til maydonlari."""
    subject_key, custom_name, language_key = _SUBJECT_MAP.get(course_subject or '', ('general', 'General', ''))
    fields = {'subject_key': subject_key, 'custom_subject_name': custom_name, 'language_key': '', 'skill_key': ''}
    if language_key in _SUPPORTED_LANGUAGE_KEYS and skill_key:
        fields.update(language_key=language_key, skill_key=skill_key)
    return fields


def _headers() -> dict:
    headers = {'X-Organization-Api-Key': settings.HOMEWORK_AI_ORG_KEY}
    internal = getattr(settings, 'HOMEWORK_AI_INTERNAL_KEY', '')
    if internal:
        headers['X-Internal-Api-Key'] = internal
    return headers


def _base() -> str:
    return settings.HOMEWORK_AI_URL.rstrip('/')


def _timeout() -> int:
    return getattr(settings, 'HOMEWORK_AI_TIMEOUT', 30)


def _html_to_text(html: str) -> str:
    text = re.sub(r'(?i)<br\s*/?>|</(p|div|li|h2|h3|blockquote)>', '\n', html or '')
    text = re.sub(r'<[^>]+>', '', text)
    return re.sub(r'\n{3,}', '\n\n', unescape(text)).strip()


def _read(field_file) -> bytes:
    with field_file.open('rb') as handle:
        return handle.read()


def task_text(assignment) -> str:
    """Vazifa sharti (xizmat uni vazifa bo'yicha bir marta saqlaydi va hamma o'quvchilarga ishlatadi)."""
    parts = [f'Title: {assignment.title}']
    for label, value in (('Description', assignment.description), ('Task', _html_to_text(assignment.body))):
        if (value or '').strip():
            parts.append(f'{label}: {value.strip()}')
    if assignment.attachment:  # o'qituvchining vazifa fayli (shart matni shu yerda bo'lishi mumkin)
        try:
            text = material_text.extract_text(
                _read(assignment.attachment), assignment.attachment_name or assignment.attachment.name, max_chars=TASK_CHARS)
            parts.append(f'Task file text:\n{text}')
        except Exception:  # noqa: BLE001 — shart fayli o'qilmasa ham yuboraveramiz
            pass
    open_questions = [q for q in assignment.questions.all() if q.type in hw_questions.OPEN_TYPES]
    if open_questions:  # savolli vazifa: xizmat faqat ochiq savollarni baholaydi (har biri alohida, ball og'irligi bilan)
        parts.append('Open questions (grade each separately; points are weights; the student answers are numbered the same way):\n' + '\n'.join(
            f'{number}. ({q.points} points) {q.text}' for number, q in enumerate(open_questions, start=1)))
    return '\n'.join(parts)[:TASK_CHARS]


def _text_docx(text: str) -> bytes:
    """Matnli javobni Word faylga yozadi (xizmat .docx matnini o'qiydi)."""
    import docx

    document = docx.Document()
    for line in _XML_BAD.sub('', text).split('\n'):
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _pdf_from_parts(parts: list) -> bytes:
    """Bir nechta fayl (rasm/PDF) -> bitta PDF, fayllar tartibida."""
    from PIL import Image
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for name, data in parts:
        if Path(name).suffix.lower() == '.pdf':
            for page in PdfReader(io.BytesIO(data)).pages:
                writer.add_page(page)
            continue
        page_pdf = io.BytesIO()
        Image.open(io.BytesIO(hw_images.to_jpeg(hw_images.open_image(data))[1])).convert('RGB').save(page_pdf, 'PDF', resolution=100)
        writer.add_page(PdfReader(io.BytesIO(page_pdf.getvalue())).pages[0])
    if len(writer.pages) > MAX_PDF_PAGES:
        raise AIServiceError(f"Hujjat juda uzun ({len(writer.pages)} sahifa): AI {MAX_PDF_PAGES} sahifagacha qabul qiladi.")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def build_upload(submission) -> tuple:
    """Topshiriqni xizmatga yuboriladigan bitta faylga keltiradi: `(fayl nomi, bayt)`. Yaroqsiz bo'lsa `AIServiceError`
    (topshiriq o'qituvchiga qo'lda baholashga tushadi).
      - bitta fayl (PDF, rasm, Word, audio): o'zi, o'zgarishsiz;
      - fayl yo'q: ochiq savollarga javoblar yoki izohga yozilgan matn -> .docx;
      - bir nechta rasm/PDF: bitta PDFga yig'iladi (fayllar tartibida)."""
    files = []
    if submission.file:
        files.append((submission.original_name or submission.file.name, submission.file))
    files.extend((extra.original_name or extra.file.name, extra.file) for extra in submission.extra_files.all())
    if not files:
        text = hw_questions.open_answers_text(submission)
        if not text and not submission.assignment.questions.exists():
            text = (submission.comment or '').strip()  # savolsiz va faylsiz vazifa: javob izoh maydoniga yozilgan matn
        if not text:
            raise AIServiceError("Baholash uchun javob yo'q.")
        return 'answer.docx', _text_docx(text)
    if len(files) == 1:
        name, field_file = files[0]
        return name, _read(field_file)
    suffixes = {Path(name).suffix.lower() for name, _ in files}
    if not suffixes <= (_IMAGE_EXT | {'.pdf'}):
        raise AIServiceError("AI bir nechta Word/audio faylni birga tekshirolmaydi.")
    if len(files) > MAX_FILES_IN_PDF:
        raise AIServiceError(f"AI {MAX_FILES_IN_PDF} tadan ko'p faylni birga tekshirmaydi.")
    try:
        return 'homework.pdf', _pdf_from_parts([(name, _read(field_file)) for name, field_file in files])
    except hw_images.ImageError as exc:
        raise AIServiceError("Rasm faylini o'qib bo'lmadi.") from exc


def _extra_instructions(submission) -> str:
    """O'qituvchi ko'rsatmasi + (xizmatning standart tilidan boshqa bo'lsa) javob tili."""
    parts = [(submission.assignment.extra_instructions or '').strip()]
    language = _LANGUAGES.get(submission.feedback_language)
    if language:
        parts.append(f'Write all feedback for the student in {language}.')
    return '\n'.join(part for part in parts if part)[:4000]  # xizmat chegarasi — 4000 belgi


def submit(submission, attempt: int = 0) -> str:
    """Topshiriqni xizmatga yuboradi, xizmatdagi submission id'sini qaytaradi."""
    assignment = submission.assignment
    student = submission.student
    teacher = assignment.course.teacher
    filename, payload = build_upload(submission)
    text = task_text(assignment)
    data = {
        'teacher_external_id': str(teacher.id),
        'teacher_name': f'{teacher.first_name} {teacher.last_name}'.strip() or teacher.username,
        'student_external_id': str(student.id),
        'student_name': f'{student.first_name} {student.last_name}'.strip() or student.username,
        # Xizmat bir xil id'ni dublikat deb hisoblaydi — qayta tekshirishda har urinish uchun yangi id
        'external_submission_id': str(submission.id) if attempt == 0 else f'{submission.id}-r{attempt}',
        # Vazifa sharti shu id bilan bir marta saqlanadi; shart o'zgarsa id ham o'zgaradi (eskisi qolib ketmasin)
        'external_assignment_id': f'{assignment.id}-{hashlib.sha1(text.encode()).hexdigest()[:8]}',
        'task_text': text,
        'extra_instructions': _extra_instructions(submission),
        **subject_fields(assignment.course.subject, assignment.skill_key),
    }
    try:
        response = requests.post(
            f'{_base()}/submissions', data=data, files={'file': (filename, payload)},
            headers=_headers(), timeout=_timeout(),
        )
    except requests.RequestException as exc:
        raise AIServiceError(f"AI xizmatiga ulanib bo'lmadi: {exc}") from exc
    if response.status_code != 200:
        raise AIServiceError(f'AI xizmati {response.status_code} qaytardi: {response.text[:200]}')
    external_id = (response.json() or {}).get('id')
    if not external_id:
        raise AIServiceError('AI xizmati submission id qaytarmadi.')
    return str(external_id)


def fetch(external_id: str) -> dict:
    try:
        response = requests.get(f'{_base()}/submissions/{external_id}', headers=_headers(), timeout=_timeout())
    except requests.RequestException as exc:
        raise AIServiceError(f"AI xizmatiga ulanib bo'lmadi: {exc}") from exc
    if response.status_code == 404:
        return {'status': 'not_found'}
    if response.status_code != 200:
        raise AIServiceError(f'AI xizmati {response.status_code} qaytardi: {response.text[:200]}')
    return response.json()
