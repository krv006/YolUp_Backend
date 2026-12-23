"""Doska service layer — chizish, o'chirish (sabab bilan), ruxsat, PDF -> chat."""
import json
import uuid

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.core import audit
from apps.core.limits import limited_text
from apps.lessons.models import Course, Enrollment, Lesson, LessonBan

from . import realtime
from .code_highlight import CODE_LANGUAGE_IDS, CODE_LANGUAGES
from .models import SHEET_H, SHEET_W, BoardErase, BoardGrant, BoardSheet

MAX_STROKE_POINTS = 2000
MAX_STROKES_PER_SHEET = 3000
MAX_SHEETS = 200  # bitta darsda (cheksiz sahifa ochib bazani to'ldirib bo'lmasin, 2026-12-06 audit)


def _sheet_index(value) -> int:
    """Sahifa raqami: 0..MAX_SHEETS-1. Noto'g'ri/manfiy qiymat 400 (avval 500 berardi)."""
    try:
        index = int(value or 0)
    except (TypeError, ValueError, OverflowError):
        raise ValidationError({'sheet': _("Sahifa raqami butun son bo'lishi kerak.")}) from None
    if not 0 <= index < MAX_SHEETS:
        raise ValidationError({'sheet': _("Sahifa raqami 0 dan %(n)s gacha.") % {'n': MAX_SHEETS - 1}})
    return index


def _width(stroke: dict) -> int:
    try:
        return max(1, min(24, int(float(stroke.get('width', 3)))))
    except (TypeError, ValueError, OverflowError):
        raise ValidationError({'stroke': _("Chiziq qalinligi son bo'lishi kerak.")}) from None
MAX_CODE_CHARS = 6000
MAX_TEXT_CHARS = 2000  # matn va formula
MAX_TITLE_CHARS = 120


def _get_lesson(lesson_id) -> Lesson:
    try:
        return Lesson.objects.select_related('course').get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))


def _is_teacher(user: User, lesson: Lesson) -> bool:
    """Doskani boshqaradi: kurs o'qituvchisi yoki jonli darsdagi tashkilotchi (2026-12-06)."""
    if lesson.course.teacher_id == user.id:
        return True
    return lesson.host_delegate_id == user.id and lesson.status == Lesson.Status.LIVE


def _is_student(user: User, lesson: Lesson) -> bool:
    return Enrollment.objects.filter(
        course=lesson.course, student=user, status=Enrollment.Status.APPROVED,
    ).exists()


def not_open_reason(user: User, lesson: Lesson):
    """Guruh a'zosiga doska hozir nega yopiq (ochiq bo'lsa yoki a'zo bo'lmasa None). O'quvchi doskani dars boshlangach ko'radi:
    jonli darsga kirish (`issue_room_token`) kabi, aks holda boshlanmagan darsning tayyorlab qo'yilgan doskasi ko'rinib qoladi."""
    if _is_teacher(user, lesson) or not _is_student(user, lesson):
        return None
    if lesson.status == Lesson.Status.SCHEDULED:
        return _('Dars hali boshlanmagan.')
    if lesson.status == Lesson.Status.CANCELLED:
        return _('Dars bekor qilingan.')
    return None


def can_view(user: User, lesson: Lesson) -> bool:
    if _is_teacher(user, lesson):
        return True
    if lesson.status not in (Lesson.Status.LIVE, Lesson.Status.FINISHED):
        return False
    if lesson.status == Lesson.Status.LIVE and LessonBan.objects.filter(lesson=lesson, student=user).exists():
        return False  # jonli darsdan chetlatilgan; dars tugagach doska materiallarda ochiladi
    return _is_student(user, lesson)


def can_draw(user: User, lesson: Lesson) -> bool:
    """O'quvchi: ruxsat berilgan, hali guruhda, darsdan chetlatilmagan va dars tugamagan bo'lsa. Ruxsat yozuvining o'zi yetmaydi:
    u guruhdan chiqqanda va dars tugaganda ham bazada qoladi."""
    if _is_teacher(user, lesson):
        return True
    if lesson.status in (Lesson.Status.FINISHED, Lesson.Status.CANCELLED):
        return False
    return BoardGrant.objects.filter(lesson=lesson, student=user).exists() and can_view(user, lesson)


# Matematik vosita (MathLive formulalar, SymPy yechuvchi) FAQAT matematika
# kurslarida, davriy jadval FAQAT kimyo kurslarida — `Course.subject` endi
# erkin matn emas, tayin ro'yxatdan tanlanadi, shuning uchun oddiy tenglik
# yetarli (regex/imlo xatosi xavfi yo'q).
def is_math_lesson(lesson: Lesson) -> bool:
    return lesson.course.subject == Course.Subject.MATH


def is_chemistry_lesson(lesson: Lesson) -> bool:
    return lesson.course.subject == Course.Subject.CHEMISTRY


def is_code_lesson(lesson: Lesson) -> bool:
    """Kod muharriri (Notepad++ uslubi) tugmasi faqat informatika kurslarida ko'rsatiladi; `code` elementining o'zi
    barcha fanlarda saqlanadi (oddiy matndan xavfsizlik jihatidan farqi yo'q — `math` bilan bir xil qoida)."""
    return lesson.course.subject == Course.Subject.COMPUTER_SCIENCE


def permission_mode(lesson: Lesson) -> str:
    """`teacher` — hech kimga ruxsat berilmagan; `everyone` — kursdagi hamma o'quvchida bor; aks holda `selected`."""
    enrolled = set(Enrollment.objects.filter(
        course=lesson.course, status=Enrollment.Status.APPROVED,
    ).values_list('student_id', flat=True))
    granted = set(BoardGrant.objects.filter(lesson=lesson).values_list('student_id', flat=True)) & enrolled
    if not granted:
        return 'teacher'
    return 'everyone' if enrolled and granted == enrolled else 'selected'


_CURRENT_SHEET_TTL = 12 * 3600


def _current_sheet_key(lesson_id) -> str:
    return f'board:current-sheet:{lesson_id}'


def current_sheet(lesson, last_index: int) -> int:
    """O'qituvchi hozir ochib turgan sahifa (u chizsa yoki `current-sheet/` bilan belgilasa yangilanadi); noma'lum bo'lsa — oxirgisi."""
    value = cache.get(_current_sheet_key(lesson.id))
    return value if isinstance(value, int) and 0 <= value <= last_index else last_index


def _remember_current_sheet(lesson_id, index: int) -> bool:
    """Yangi qiymatni eslab qoladi; o'zgargan bo'lsa True (shunda socket orqali tarqatiladi)."""
    key = _current_sheet_key(lesson_id)
    changed = cache.get(key) != index
    cache.set(key, index, _CURRENT_SHEET_TTL)
    return changed


def set_current_sheet(*, user: User, lesson_id, index) -> int:
    lesson = _get_lesson(lesson_id)
    if not _is_teacher(user, lesson):
        raise PermissionDenied(_("Joriy sahifani faqat o'qituvchi belgilaydi."))
    try:
        index = int(index)
    except (TypeError, ValueError, OverflowError):
        raise ValidationError({'sheet': _("Sahifa raqami son bo'lishi kerak.")}) from None
    if not lesson.board_sheets.filter(index=index).exists():
        raise ValidationError({'sheet': _("Bunday sahifa yo'q.")})
    if _remember_current_sheet(lesson.id, index):
        realtime.broadcast_current_sheet(lesson.id, index)
    return index


def get_board(*, user: User, lesson_id) -> dict:
    lesson = _get_lesson(lesson_id)
    if not can_view(user, lesson):
        raise PermissionDenied(not_open_reason(user, lesson) or _("Doskani ko'rish huquqingiz yo'q."))
    sheets = list(lesson.board_sheets.all())
    if not sheets:
        # dars boshida hamma birdan ochadi: birinchisi yaratadi, qolganlari o'shani oladi
        sheets = [BoardSheet.objects.get_or_create(lesson=lesson, index=0)[0]]
    is_teacher = _is_teacher(user, lesson)
    result = {
        'sheets': [{'index': s.index, 'title': s.title, 'strokes': s.strokes} for s in sheets],
        'current_sheet': current_sheet(lesson, sheets[-1].index),
        'can_draw': can_draw(user, lesson),
        # Kim chiza oladi: `teacher` (faqat o'qituvchi) | `selected` (ba'zi o'quvchilar) | `everyone` (hamma) —
        # sahifa yangilansa ham yo'qolmaydi (ruxsatlar bazada)
        'permission_mode': permission_mode(lesson),
        'is_teacher': is_teacher,
        'size': [SHEET_W, SHEET_H],
        'subject': lesson.course.subject,
        # Frontend uchun YAGONA manba: matematik vosita (MathLive math-field,
        # formula bloklari) faqat shu true bo'lganda ko'rsatiladi — fan
        # regex'ini frontendda takrorlash SHART EMAS
        'math_enabled': is_math_lesson(lesson),
        # Xuddi shunday: davriy jadval tugmasi faqat shu true bo'lganda
        # ko'rsatiladi (`GET /board/periodic-table/`ning o'zi fan bo'yicha
        # cheklanmagan — chunki ma'lumot umumiy va zararsiz, lekin UI shu
        # flag orqali faqat kimyo darslarida chiqishi kerak)
        'chemistry_enabled': is_chemistry_lesson(lesson),
        # Kod muharriri: tugma shu flag bilan; til ro'yxati — yagona manba (`auto` = matndan aniqlash)
        'code_enabled': is_code_lesson(lesson),
        'code_languages': [{'id': language_id, 'label': label} for language_id, label in CODE_LANGUAGES],
    }
    if is_teacher:
        # Diqqatsiz o'quvchilar (oynadan chiqib, hali qaytmagan) — faqat
        # o'qituvchiga, WebSocket ulanishidan oldingi holatni ham qamrab oladi
        from apps.live.services import away_students, pending_camera_requests, pending_mic_requests
        result['away_students'] = away_students(lesson)
        # Javobsiz mikrofon/kamera so'rovlari — WebSocket'dan oldin/keyin kirsa
        # ham (sahifa yangilansa ham) yo'qolib qolmasligi uchun
        result['pending_mic_requests'] = pending_mic_requests(lesson)
        result['pending_camera_requests'] = pending_camera_requests(lesson)
    return result


def _xy(stroke: dict) -> tuple:
    try:
        x = float(stroke.get('x', 60))
        y = float(stroke.get('y', 60))
    except (TypeError, ValueError, OverflowError):
        raise ValidationError({'stroke': _("Koordinata noto'g'ri.")})
    return round(max(0, min(SHEET_W - 40, x)), 1), round(max(0, min(SHEET_H - 20, y)), 1)


def _text_size(stroke: dict, default: int = 24) -> int:
    try:
        return max(12, min(48, int(stroke.get('size', default))))
    except (TypeError, ValueError, OverflowError):
        raise ValidationError({'stroke': _("O'lcham noto'g'ri.")})


def _box_width(stroke: dict, x: float):
    """Matn/kod qutisining ixtiyoriy kengligi (o'lchamini o'zgartirganda); berilmasa None."""
    raw = stroke.get('w')
    if raw in (None, ''):
        return None
    try:
        width = float(raw)
    except (TypeError, ValueError, OverflowError):
        raise ValidationError({'stroke': _("Kenglik noto'g'ri.")})
    return round(max(40.0, min(SHEET_W - x, width)), 1)


def _validate_stroke(stroke: dict) -> dict:
    if not isinstance(stroke, dict):
        raise ValidationError({'stroke': _("Obyekt bo'lishi kerak.")})
    # Kod bloki (Notepad++ uslubi): boshidagi probellar (indent) saqlanadi, til ro'yxatdan; ranglashni frontend qiladi
    if stroke.get('type') == 'code':
        text = str(stroke.get('text') or '').replace('\r\n', '\n').rstrip()
        if not text.strip():
            raise ValidationError({'stroke': _("Kod bo'sh.")})
        limited_text(text, 'stroke', MAX_CODE_CHARS)
        language = str(stroke.get('language') or 'auto').strip().lower()
        if language not in CODE_LANGUAGE_IDS:
            raise ValidationError({'language': _("Noma'lum dasturlash tili.")})
        x, y = _xy(stroke)
        clean = {
            'type': 'code', 'text': text, 'language': language, 'x': x, 'y': y,
            'size': _text_size(stroke, 20), 'color': str(stroke.get('color', '#1c1e3a'))[:9],
        }
        width = _box_width(stroke, x)
        if width:
            clean['w'] = width
        return clean
    # MathLive formula bloki (LaTeX) — barcha fanlarda (mahsulot qarori):
    # bu shunchaki LaTeX matn, oddiy `text` elementidan xavfsizlik jihatidan
    # farqi yo'q. FAQAT yechuvchi (`solve_formula`, SymPy) matematika
    # kurslari bilan cheklangan — formulani CHIZISH bilan uni YECHISH boshqa-
    # boshqa narsa.
    if stroke.get('type') == 'math':
        latex = str(stroke.get('latex') or '').strip()
        if not latex:
            raise ValidationError({'stroke': _("Formula bo'sh.")})
        limited_text(latex, 'stroke', MAX_TEXT_CHARS)
        try:
            x = float(stroke.get('x', 60))
            y = float(stroke.get('y', 60))
        except (TypeError, ValueError, OverflowError):
            raise ValidationError({'stroke': _("Koordinata noto'g'ri.")})
        return {
            'type': 'math',
            'latex': latex,
            'x': round(max(0, min(SHEET_W - 40, x)), 1),
            'y': round(max(0, min(SHEET_H - 20, y)), 1),
            'size': _text_size(stroke),
            'color': str(stroke.get('color', '#1c1e3a'))[:9],
        }
    # Matn elementi (formula bloklari) — chiziq emas
    if stroke.get('type') == 'text':
        text = str(stroke.get('text') or '').strip()
        if not text:
            raise ValidationError({'stroke': _("Matn bo'sh.")})
        limited_text(text, 'stroke', MAX_TEXT_CHARS)
        try:
            x = float(stroke.get('x', 60))
            y = float(stroke.get('y', 60))
        except (TypeError, ValueError, OverflowError):
            raise ValidationError({'stroke': _("Koordinata noto'g'ri.")})
        clean = {
            'type': 'text',
            'text': text,
            'x': round(max(0, min(SHEET_W - 40, x)), 1),
            'y': round(max(0, min(SHEET_H - 20, y)), 1),
            'size': _text_size(stroke),
            'color': str(stroke.get('color', '#1c1e3a'))[:9],
        }
        width = _box_width(stroke, clean['x'])
        if width:
            clean['w'] = width
        return clean
    # Shakllar: to'g'ri chiziq/strelka, to'rtburchak, ellips — front doskasining
    # to'liq asboblar paneli uchun (hammasi saqlanadi va PDF'ga tushadi)
    if stroke.get('type') in ('line', 'rect', 'ellipse'):
        kind = stroke['type']

        def _coord(name, limit):
            try:
                return round(max(0, min(limit, float(stroke.get(name, 0)))), 1)
            except (TypeError, ValueError, OverflowError):
                raise ValidationError({
                    'stroke': _("'%(name)s' koordinatasi noto'g'ri.") % {'name': name},
                })

        clean = {
            'type': kind,
            'color': str(stroke.get('color', '#1c1e3a'))[:9],
            'width': _width(stroke),
        }
        if kind == 'line':
            clean.update(
                x1=_coord('x1', SHEET_W), y1=_coord('y1', SHEET_H),
                x2=_coord('x2', SHEET_W), y2=_coord('y2', SHEET_H),
                arrow=bool(stroke.get('arrow', False)),
            )
        else:
            clean.update(
                x=_coord('x', SHEET_W), y=_coord('y', SHEET_H),
                w=max(2, _coord('w', SHEET_W)), h=max(2, _coord('h', SHEET_H)),
            )
        return clean

    points = stroke.get('points') or []
    if not isinstance(points, list) or len(points) < 2:
        raise ValidationError({'stroke': _('Kamida 2 nuqta kerak.')})
    if len(points) > MAX_STROKE_POINTS:
        points = points[::2][:MAX_STROKE_POINTS]  # siyraklashtirish
    clean = []
    for p in points:
        try:
            x, y = float(p[0]), float(p[1])
        except (TypeError, ValueError, IndexError, OverflowError, KeyError):
            raise ValidationError({'stroke': _("Nuqta formati noto'g'ri.")})
        clean.append([round(max(0, min(SHEET_W, x)), 1), round(max(0, min(SHEET_H, y)), 1)])
    color = str(stroke.get('color', '#1c1e3a'))[:9]
    width = _width(stroke)
    result = {'points': clean, 'color': color, 'width': width}
    # Marker (highlighter) — shaffof qalam: front globalAlpha bilan chizadi,
    # PDF'da ham xuddi shu shaffoflik qo'llanadi
    try:
        opacity = float(stroke.get('opacity', 1))
    except (TypeError, ValueError, OverflowError):
        opacity = 1
    if opacity < 1:
        result['opacity'] = round(max(0.15, min(1, opacity)), 2)
    return result


@transaction.atomic
def add_stroke(*, user: User, lesson_id, sheet_index: int, stroke: dict) -> dict:
    lesson = _get_lesson(lesson_id)
    if not can_draw(user, lesson):
        raise PermissionDenied(_("Chizish uchun o'qituvchidan ruxsat oling."))
    index = _sheet_index(sheet_index)
    clean = _validate_stroke(stroke)
    clean['id'] = uuid.uuid4().hex[:12]
    clean['by'] = user.first_name or user.username
    clean['by_id'] = str(user.id)
    # `strokes` (megabaytlab JSON) Python'ga yuklanmaydi: qator qulflanadi, PostgreSQL'da chiziq `||` bilan oxiriga qo'shiladi
    sheets = BoardSheet.objects.select_for_update().only('id', 'index', 'lesson_id')
    if index == 0 or _is_teacher(user, lesson):
        sheet, _created = sheets.get_or_create(lesson=lesson, index=index)
    else:
        sheet = sheets.filter(lesson=lesson, index=index).first()  # yangi varaq ochish o'qituvchida (`add_sheet`)
        if sheet is None:
            raise ValidationError({'sheet': _("Bunday sahifa yo'q.")})
    if connection.vendor == 'postgresql':
        with connection.cursor() as cursor:
            cursor.execute(
                f'UPDATE {BoardSheet._meta.db_table} SET strokes = strokes || %s::jsonb, updated_at = %s '
                'WHERE id = %s AND jsonb_array_length(strokes) < %s',
                [json.dumps([clean]), timezone.now(), sheet.pk, MAX_STROKES_PER_SHEET],
            )
            if cursor.rowcount == 0:
                raise ValidationError(_("Bu sheet to'ldi — yangisini oching."))
    else:
        sheet.refresh_from_db(fields=['strokes'])
        if len(sheet.strokes) >= MAX_STROKES_PER_SHEET:
            raise ValidationError(_("Bu sheet to'ldi — yangisini oching."))
        sheet.strokes = [*sheet.strokes, clean]
        sheet.save(update_fields=['strokes', 'updated_at'])
    # Real-time: barcha ulangan ishtirokchilarga bir zumda (WS, polling emas)
    transaction.on_commit(
        lambda: realtime.broadcast_stroke(lesson.id, sheet.index, clean)
    )
    if _is_teacher(user, lesson) and _remember_current_sheet(lesson.id, sheet.index):
        # chiziq hodisasidan KEYIN (mijozlar `stroke` ni birinchi kutadi)
        transaction.on_commit(lambda: realtime.broadcast_current_sheet(lesson.id, sheet.index))
    return clean


_PROTECTED_FIELDS = {'id', 'by', 'by_id', 'edited_by'}


def _bounds(element: dict):
    """Geometrik elementning chegarasi (minx, miny, maxx, maxy); matn/formula/kod uchun None (ularda faqat langar nuqta)."""
    kind = element.get('type')
    try:
        if kind == 'line':
            xs, ys = [element['x1'], element['x2']], [element['y1'], element['y2']]
        elif kind in ('rect', 'ellipse'):
            xs, ys = [element['x'], element['x'] + element['w']], [element['y'], element['y'] + element['h']]
        elif kind in ('text', 'math', 'code'):
            return None
        else:
            xs, ys = [p[0] for p in element['points']], [p[1] for p in element['points']]
        return min(xs), min(ys), max(xs), max(ys)
    except (KeyError, TypeError, IndexError, ValueError):
        raise ValidationError({'stroke': _("Element geometriyasi noto'g'ri.")}) from None


def _moved(element: dict, dx, dy) -> dict:
    """Elementni (dx, dy) ga suradi. Geometrik shakl sheet chegarasidan chiqib ketmaydi (surish kesiladi, shakl buzilmaydi);
    matn/formula/kod langari esa validatsiyada kesiladi."""
    try:
        dx, dy = float(dx), float(dy)
    except (TypeError, ValueError, OverflowError):
        raise ValidationError({'move': _("Surish [dx, dy] sonlar bo'lishi kerak.")}) from None
    bounds = _bounds(element)
    moved = dict(element)
    if bounds is None:
        moved['x'] = float(element.get('x', 60)) + dx
        moved['y'] = float(element.get('y', 60)) + dy
        return moved
    min_x, min_y, max_x, max_y = bounds
    dx = max(-min_x, min(dx, SHEET_W - max_x))
    dy = max(-min_y, min(dy, SHEET_H - max_y))
    kind = element.get('type')
    if kind == 'line':
        moved.update(x1=element['x1'] + dx, x2=element['x2'] + dx, y1=element['y1'] + dy, y2=element['y2'] + dy)
    elif kind in ('rect', 'ellipse'):
        moved.update(x=element['x'] + dx, y=element['y'] + dy)
    else:
        moved['points'] = [[p[0] + dx, p[1] + dy] for p in element['points']]
    return moved


@transaction.atomic
def update_stroke(*, user: User, lesson_id, sheet_index, stroke_id, changes=None, move=None) -> dict:
    """Doskadagi mavjud elementni o'zgartiradi (Zoom doskasidagi "tahrirlash rejimi"): matnni tahrirlash, rang/o'lcham/kenglik,
    shakl koordinatalari (`changes`) va ko'chirish (`move: [dx, dy]`). Turi (`type`), `id` va muallif o'zgarmaydi.
    O'qituvchi hamma narsani, ruxsat olgan o'quvchi faqat O'ZI yozganini tahrirlaydi. Oxirgi yozuv g'olib (bir vaqtda ikki kishi
    bir elementni o'zgartirsa)."""
    lesson = _get_lesson(lesson_id)
    if not can_draw(user, lesson):
        raise PermissionDenied(_("Tahrirlash uchun o'qituvchidan ruxsat oling."))
    if changes is not None and not isinstance(changes, dict):
        raise ValidationError({'changes': _("'changes' obyekt bo'lishi kerak.")})
    if move is not None and not (isinstance(move, (list, tuple)) and len(move) == 2):
        raise ValidationError({'move': _("Surish [dx, dy] ko'rinishida bo'lishi kerak.")})
    if not changes and not move:
        raise ValidationError({'changes': _("Nima o'zgarishi ko'rsatilmadi.")})
    try:
        sheet = BoardSheet.objects.select_for_update().get(lesson=lesson, index=_sheet_index(sheet_index))
    except BoardSheet.DoesNotExist:
        raise NotFound(_('Sheet topilmadi.'))
    position = next((i for i, item in enumerate(sheet.strokes) if item.get('id') == stroke_id), None)
    if position is None:
        raise NotFound(_('Element topilmadi.'))
    current = sheet.strokes[position]
    if not _is_teacher(user, lesson) and current.get('by_id') != str(user.id):
        raise PermissionDenied(_("Faqat o'zingiz yozgan elementni tahrirlay olasiz."))
    if changes and 'type' in changes and changes['type'] != current.get('type'):
        raise ValidationError({'changes': _("Element turini o'zgartirib bo'lmaydi.")})
    merged = {**current, **{key: value for key, value in (changes or {}).items() if key not in _PROTECTED_FIELDS and key != 'type'}}
    if move:
        merged = _moved(merged, move[0], move[1])
    clean = _validate_stroke(merged)
    clean['id'] = current['id']
    clean['by'] = current.get('by', '')
    if current.get('by_id'):
        clean['by_id'] = current['by_id']
    clean['edited_by'] = user.first_name or user.username
    strokes = list(sheet.strokes)
    strokes[position] = clean
    sheet.strokes = strokes
    sheet.save(update_fields=['strokes', 'updated_at'])
    audit.record(action='board.edit', actor=user, target=lesson, meta={
        'stroke_id': clean['id'], 'fields': sorted((changes or {}).keys()) + (['move'] if move else []),
    })
    transaction.on_commit(lambda: realtime.broadcast_update(lesson.id, sheet.index, clean))
    return clean


@transaction.atomic
def add_sheet(*, user: User, lesson_id, title: str = '') -> int:
    lesson = _get_lesson(lesson_id)
    if not _is_teacher(user, lesson):
        raise PermissionDenied(_("Yangi sheet'ni faqat o'qituvchi ochadi."))
    title = _clean_title(title)
    Lesson.objects.select_for_update().only('pk').get(pk=lesson.pk)  # parallel so'rovlar bir xil raqam olmasin
    last = lesson.board_sheets.order_by('-index').first()
    index = (last.index + 1) if last else 0
    if index >= MAX_SHEETS:
        raise ValidationError({'detail': _("Doskada sahifalar soni chegarasiga yetdi.")})
    BoardSheet.objects.create(lesson=lesson, index=index, title=title)
    transaction.on_commit(lambda: realtime.broadcast_sheet(lesson.id, index, title))
    return index


def _clean_title(title) -> str:
    if title is None:
        return ''
    if not isinstance(title, str):
        raise ValidationError({'title': _("Matn bo'lishi kerak.")})
    return limited_text(title, 'title', MAX_TITLE_CHARS)


@transaction.atomic
def rename_sheet(*, user: User, lesson_id, index: int, title) -> dict:
    """Sahifa nomini o'zgartiradi (bo'sh qator — nomni o'chiradi). Faqat o'qituvchi."""
    lesson = _get_lesson(lesson_id)
    if not _is_teacher(user, lesson):
        raise PermissionDenied(_("Sahifa nomini faqat o'qituvchi o'zgartiradi."))
    title = _clean_title(title)
    sheet, _created = BoardSheet.objects.get_or_create(lesson=lesson, index=_sheet_index(index))
    sheet.title = title
    sheet.save(update_fields=['title', 'updated_at'])
    transaction.on_commit(lambda: realtime.broadcast_sheet_renamed(lesson.id, sheet.index, title))
    return {'index': sheet.index, 'title': sheet.title}


@transaction.atomic
def erase_strokes(*, user: User, lesson_id, sheet_index: int, stroke_ids: list, reason: str) -> int:
    """O'chirish. Sabab IXTIYORIY (2026-11-25, mahsulot egasi): bo'sh bo'lsa o'quvchiga xabar ketmaydi
    (`reason: ""`), lekin o'chirish jurnali va audit yozuvi saqlanadi."""
    reason = str(reason or '').strip()
    if stroke_ids and not (isinstance(stroke_ids, list) and all(isinstance(i, str) for i in stroke_ids)):
        raise ValidationError({'stroke_ids': _("Element id'lari ro'yxati bo'lishi kerak.")})
    if not stroke_ids:
        raise ValidationError({'stroke_ids': _("Nimani o'chirish ko'rsatilmadi.")})
    lesson = _get_lesson(lesson_id)
    if not can_draw(user, lesson):
        raise PermissionDenied(_("O'chirish uchun ruxsat yo'q."))
    try:
        sheet = BoardSheet.objects.select_for_update().get(lesson=lesson, index=_sheet_index(sheet_index))
    except BoardSheet.DoesNotExist:
        raise NotFound(_('Sheet topilmadi.'))
    ids = set(stroke_ids)
    before = len(sheet.strokes)
    sheet.strokes = [s for s in sheet.strokes if s.get('id') not in ids]
    removed = before - len(sheet.strokes)
    if removed:
        sheet.save(update_fields=['strokes', 'updated_at'])
        BoardErase.objects.create(
            lesson=lesson, user=user, sheet_index=sheet.index,
            reason=reason, stroke_ids=list(ids),
        )
        audit.record(action='board.erase', actor=user, target=lesson, meta={'reason': reason, 'count': removed})
        transaction.on_commit(lambda: realtime.broadcast_erase(
            lesson.id, sheet.index, list(ids),
            user.first_name or user.username, reason,
        ))
    return removed


MAX_REPLACE_PIECES = 64


def _pieces_follow_line(original: list, pieces: list, tolerance: float) -> bool:
    """Bo'laklar asl chiziq ustida yotadimi: silgich faqat olib tashlaydi, yangi shakl chiza olmaydi. Har nuqta va
    qo'shni nuqtalar o'rtasi asl chiziqning biror kesmasiga `tolerance` dan yaqin bo'lishi kerak. Bo'laklar asl tartibda
    keladi, shuning uchun qidiruv oxirgi topilgan kesmadan boshlanadi."""
    segments = list(zip(original, original[1:]))

    def near(x, y, segment) -> bool:
        (ax, ay), (bx, by) = segment
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length)) if length else 0.0
        return (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2 <= tolerance ** 2

    cursor = 0
    for piece in pieces:
        points = piece['points']
        middles = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(points, points[1:])]
        checked = [points[0]] + [p for pair in zip(middles, points[1:]) for p in pair]
        for x, y in checked:
            for step in range(len(segments)):
                index = (cursor + step) % len(segments)
                if near(x, y, segments[index]):
                    cursor = index
                    break
            else:
                return False
    return True


@transaction.atomic
def replace_stroke(*, user: User, lesson_id, sheet_index, stroke_id, pieces) -> list:
    """Qisman o'chirish (silgich chiziqning o'rtasidan o'tdi): bitta qo'lda chizilgan chiziq qolgan bo'laklariga
    almashtiriladi — bitta tranzaksiyada va bitta `board_replace` WS hodisasi bilan (o'chirish + N ta qo'shish emas,
    shuning uchun boshqalarda "miltillash" bo'lmaydi). Bo'laklar asl chiziqning joyiga (qatlam tartibi saqlanadi), uning
    muallifi va shaffofligi bilan yoziladi. Har almashtirish auditga tushadi. Qisman o'chirish tahrir hisoblanadi va
    o'chirish jurnaliga (`BoardErase`) yozilmaydi; `pieces: []` — chiziq butunlay o'chdi, u jurnalga yoziladi.
    Ruxsat — `erase` bilan bir xil, lekin birovning chizig'ida o'quvchi faqat o'chira oladi: bo'laklar asl chiziq ustida
    bo'lishi shart, rang va qalinlik asl chiziqdan olinadi (aks holda uning nomidan boshqa narsa chizib qo'yish mumkin)."""
    lesson = _get_lesson(lesson_id)
    if not can_draw(user, lesson):
        raise PermissionDenied(_("O'chirish uchun ruxsat yo'q."))
    if not isinstance(pieces, list):
        raise ValidationError({'pieces': _("'pieces' ro'yxat bo'lishi kerak.")})
    if len(pieces) > MAX_REPLACE_PIECES:
        raise ValidationError({'pieces': _("Bo'laklar juda ko'p.")})
    try:
        sheet = BoardSheet.objects.select_for_update().get(lesson=lesson, index=_sheet_index(sheet_index))
    except (BoardSheet.DoesNotExist, TypeError, ValueError):
        raise NotFound(_('Sheet topilmadi.'))
    position = next((i for i, item in enumerate(sheet.strokes) if item.get('id') == stroke_id), None)
    if position is None:
        raise NotFound(_('Element topilmadi.'))
    original = sheet.strokes[position]
    if original.get('type') or 'points' not in original:
        raise ValidationError({'stroke_id': _("Faqat qo'lda chizilgan chiziqni bo'laklash mumkin.")})
    if len(sheet.strokes) - 1 + len(pieces) > MAX_STROKES_PER_SHEET:
        raise ValidationError(_("Bu sheet to'ldi — yangisini oching."))
    own = _is_teacher(user, lesson) or original.get('by_id') == str(user.id)
    allowed = ('points', 'color', 'width') if own else ('points',)
    new = []
    for piece in pieces:
        if not isinstance(piece, dict):
            raise ValidationError({'pieces': _("Har bo'lak obyekt bo'lishi kerak.")})
        clean = _validate_stroke({
            'color': original.get('color'), 'width': original.get('width'), 'opacity': original.get('opacity', 1),
            **{key: piece[key] for key in allowed if key in piece},
        })
        clean['id'] = uuid.uuid4().hex[:12]
        clean['by'] = original.get('by', '')
        if original.get('by_id'):
            clean['by_id'] = original['by_id']
        new.append(clean)
    if not own:
        total = sum(len(piece['points']) for piece in new)
        if total > max(MAX_STROKE_POINTS, 2 * len(original['points']) + 2 * len(new)):
            raise ValidationError({'pieces': _("Bo'laklar juda ko'p.")})
        if not _pieces_follow_line(original['points'], new, max(6.0, original.get('width') or 0)):
            raise PermissionDenied(_("Faqat o'zingiz yozgan elementni tahrirlay olasiz."))
    strokes = list(sheet.strokes)
    strokes[position:position + 1] = new
    sheet.strokes = strokes
    sheet.save(update_fields=['strokes', 'updated_at'])
    if not new:
        BoardErase.objects.create(lesson=lesson, user=user, sheet_index=sheet.index, reason='', stroke_ids=[stroke_id])
    audit.record(action='board.replace', actor=user, target=lesson, meta={
        'stroke_id': stroke_id, 'pieces': len(new), 'author_id': original.get('by_id', ''),
    })
    transaction.on_commit(lambda: realtime.broadcast_replace(lesson.id, sheet.index, stroke_id, new))
    return new


@transaction.atomic
def grant_draw(*, teacher: User, lesson_id, student_id) -> bool:
    lesson = _get_lesson(lesson_id)
    if not _is_teacher(teacher, lesson):
        raise PermissionDenied(_("Ruxsatni faqat kurs o'qituvchisi beradi."))
    try:
        student = User.objects.get(pk=student_id, role=User.Role.STUDENT)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'quvchi topilmadi."))
    if not _is_student(student, lesson):  # dars boshlanishidan oldin ham berib qo'yiladi, lekin dars boshlangach ishlaydi
        raise NotFound(_("O'quvchi topilmadi yoki bu kursda emas."))
    BoardGrant.objects.get_or_create(lesson=lesson, student=student)
    audit.record(action='board.grant', actor=teacher, target=lesson, meta={'student_id': str(student_id)})
    # WebSocket'ga darhol xabar — aks holda o'quvchi sahifani yangilamaguncha
    # ruxsat berilganini bilmay, chiza olmay turaverardi (2026-09-04 tuzatildi).
    transaction.on_commit(lambda: realtime.broadcast_board_granted(lesson.id, str(student_id)))
    return True


@transaction.atomic
def revoke_draw(*, teacher: User, lesson_id, student_id) -> bool:
    """Bitta o'quvchidan doskaga chizish ruxsatini qaytarib oladi (ruxsat yo'q bo'lsa ham xato emas)."""
    lesson = _get_lesson(lesson_id)
    if not _is_teacher(teacher, lesson):
        raise PermissionDenied(_("Ruxsatni faqat kurs o'qituvchisi qaytarib oladi."))
    try:
        student = User.objects.get(pk=student_id, role=User.Role.STUDENT)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'quvchi topilmadi."))
    deleted, _per_model = BoardGrant.objects.filter(lesson=lesson, student=student).delete()
    if deleted:
        audit.record(action='board.revoke', actor=teacher, target=lesson, meta={'student_id': str(student.id)})
        transaction.on_commit(lambda: realtime.broadcast_board_revoked(lesson.id, str(student.id)))
    return bool(deleted)


@transaction.atomic
def grant_many(*, teacher: User, lesson_id, student_ids=None, mode: str = '') -> dict:
    """Ommaviy ruxsat. `student_ids` — ro'yxatdagilarga beradi; `mode='all'` — kursdagi hamma o'quvchiga;
    `mode='none'` — hammasidan qaytarib oladi ("faqat men"). Qaytaradi: `{granted, revoked}`."""
    lesson = _get_lesson(lesson_id)
    if not _is_teacher(teacher, lesson):
        raise PermissionDenied(_("Ruxsatni faqat kurs o'qituvchisi beradi."))
    if mode not in ('', 'all', 'none'):
        raise ValidationError({'mode': _("'all' yoki 'none' bo'lishi kerak.")})
    enrolled = list(User.objects.filter(
        enrollments__course=lesson.course, enrollments__status=Enrollment.Status.APPROVED, role=User.Role.STUDENT,
    ).distinct())
    granted = revoked = 0
    if mode == 'none':
        for grant in list(BoardGrant.objects.filter(lesson=lesson)):
            student_id = str(grant.student_id)
            grant.delete()
            transaction.on_commit(lambda s=student_id: realtime.broadcast_board_revoked(lesson.id, s))
            revoked += 1
        audit.record(action='board.revoke_all', actor=teacher, target=lesson, meta={'revoked': revoked})
        return {'granted': 0, 'revoked': revoked}
    if mode == 'all':
        targets = enrolled
    else:
        allowed = {str(student.id): student for student in enrolled}
        if student_ids and not isinstance(student_ids, (list, tuple)):
            raise ValidationError({'student_ids': _("Ro'yxat bo'lishi kerak.")})
        wanted = list(dict.fromkeys(str(i) for i in (student_ids or [])))
        if not wanted:
            raise ValidationError({'student_ids': _("O'quvchilar ro'yxati yoki mode kerak.")})
        unknown = [i for i in wanted if i not in allowed]
        if unknown:
            raise NotFound(_("O'quvchi topilmadi yoki bu kursda emas."))
        targets = [allowed[i] for i in wanted]
    for student in targets:
        _grant, created = BoardGrant.objects.get_or_create(lesson=lesson, student=student)
        if created:
            granted += 1
            transaction.on_commit(lambda s=str(student.id): realtime.broadcast_board_granted(lesson.id, s))
    audit.record(action='board.grant_many', actor=teacher, target=lesson, meta={'granted': granted, 'mode': mode})
    return {'granted': granted, 'revoked': 0}


def send_to_chat(*, teacher: User, lesson_id):
    """Doskani qo'lda guruh chatiga PDF fayl sifatida yuboradi. Qaytaradi: yaratilgan xabar."""
    lesson = _get_lesson(lesson_id)
    if not _is_teacher(teacher, lesson):
        raise PermissionDenied(_("Doskani chatga faqat kurs o'qituvchisi yuboradi."))
    message = publish_board_pdf(lesson)
    if message is None:
        raise ValidationError({'detail': _("Doska bo'sh — yuboradigan narsa yo'q.")})
    return message


# ── PDF: dars tugagach doska lentasi PDF bo'lib guruh chatga tushadi ──────

def _pdf_path(lesson: Lesson):
    from pathlib import Path
    base = Path(settings.BASE_DIR) / 'private' / 'boards'
    base.mkdir(parents=True, exist_ok=True)
    return base / f'{lesson.id}.pdf'


def _math_png(latex: str, color: str):
    """LaTeX -> PNG (matplotlib mathtext — TeX o'rnatilishi shart emas).
    MathLive'dan kelgan formulalarning mutlaq ko'pchiligini qamraydi."""
    import io

    from matplotlib import mathtext

    buf = io.BytesIO()
    mathtext.math_to_image(f'${latex}$', buf, dpi=200, format='png', color=color)
    buf.seek(0)
    return buf


def _pdf_mono_font() -> str:
    """PDF uchun monospace shrift: unicode'ni biladigan DejaVu Sans Mono, topilmasa Courier (faqat latin-1)."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    from .code_highlight import mono_font_path

    name = 'DejaVuSansMono'
    if name in pdfmetrics.getRegisteredFontNames():
        return name
    path = mono_font_path()
    if path:
        try:
            pdfmetrics.registerFont(TTFont(name, path))
            return name
        except Exception:  # noqa: BLE001
            pass
    return 'Courier'


def _pdf_code(c, s: dict, scale: float, page_h: float) -> None:
    """Kod blokini ranglab chizadi (kulrang fon + token ranglari). Xato bo'lsa ham PDF yaratilaveradi."""
    from reportlab.lib.colors import HexColor
    from reportlab.pdfbase import pdfmetrics

    from .code_highlight import BACKGROUND, LINE_HEIGHT, highlight_lines

    font = _pdf_mono_font()
    size = max(6, s.get('size', 20) * scale)
    line_height = size * LINE_HEIGHT
    x = s.get('x', 60) * scale
    y = page_h - s.get('y', 60) * scale
    lines = highlight_lines(s.get('text', ''), s.get('language', 'auto'), s.get('color', '#1c1e3a'))

    def safe(text):
        return text if font != 'Courier' else text.encode('latin-1', 'replace').decode('latin-1')

    widest = max((sum(pdfmetrics.stringWidth(safe(part), font, size) for part, _color in line) for line in lines), default=0)
    pad = 6 * scale
    box_w = s['w'] * scale if s.get('w') else widest + 2 * pad
    top = y + size * 1.05
    bottom = y - (len(lines) - 1) * line_height - size * 0.45
    c.setFillColor(HexColor(BACKGROUND))
    c.roundRect(x - pad, bottom, box_w, top - bottom, 4 * scale, stroke=0, fill=1)
    c.setFont(font, size)
    for index, line in enumerate(lines):
        cursor = x
        for part, color in line:
            try:
                c.setFillColor(HexColor(color))
            except ValueError:
                c.setFillColor(HexColor('#1c1e3a'))
            c.drawString(cursor, y - index * line_height, safe(part))
            cursor += pdfmetrics.stringWidth(safe(part), font, size)


def generate_pdf(lesson: Lesson):
    """Sheet'larni PDF sahifalarga chizadi (reportlab). Bo'sh doska -> None."""
    sheets = [s for s in lesson.board_sheets.all() if s.strokes]
    if not sheets:
        return None
    from reportlab.lib.colors import HexColor
    from reportlab.pdfgen import canvas as pdf_canvas

    target = _pdf_path(lesson)
    path = target.with_name(f'{target.stem}.{uuid.uuid4().hex[:8]}.tmp')  # o'qilayotgan fayl ustidan yozilmasin
    page_w, page_h = 842, 595  # A4 landshaft (pt)
    scale = min(page_w / SHEET_W, page_h / SHEET_H)
    c = pdf_canvas.Canvas(str(path), pagesize=(page_w, page_h))
    for sheet in sheets:
        c.setFillColorRGB(1, 1, 1)
        c.rect(0, 0, page_w, page_h, fill=1, stroke=0)
        for s in sheet.strokes:
            if s.get('type') == 'math':
                # MathLive LaTeX bloki — rasmga aylantirib joylaymiz;
                # render bo'lmasa (murakkab LaTeX) — matn fallback
                size = max(6, s.get('size', 24) * scale)
                x_pt = s.get('x', 60) * scale
                y_pt = page_h - s.get('y', 60) * scale
                try:
                    from reportlab.lib.utils import ImageReader

                    img = ImageReader(_math_png(
                        s.get('latex', ''), s.get('color', '#1c1e3a'),
                    ))
                    iw, ih = img.getSize()
                    target_h = size * 1.6
                    target_w = iw * (target_h / ih)
                    c.drawImage(
                        img, x_pt, y_pt - target_h,
                        width=target_w, height=target_h, mask='auto',
                    )
                except Exception:  # noqa: BLE001 — PDF hech qachon yiqilmasin
                    c.setFont('Courier', size)
                    safe = str(s.get('latex', '')).encode('latin-1', 'replace').decode('latin-1')
                    c.drawString(x_pt, y_pt - size, safe)
                continue
            if s.get('type') == 'code':
                _pdf_code(c, s, scale, page_h)
                continue
            if s.get('type') == 'text':
                try:
                    c.setFillColor(HexColor(s.get('color', '#1c1e3a')))
                except ValueError:
                    c.setFillColor(HexColor('#1c1e3a'))
                size = max(6, s.get('size', 24) * scale)
                font = _pdf_mono_font()  # Courier faqat latin-1: kirill va `oʻ` harflari "?" bo'lib qolardi
                c.setFont(font, size)
                y = page_h - s.get('y', 60) * scale
                for line in str(s.get('text', '')).splitlines():
                    safe = line if font != 'Courier' else line.encode('latin-1', 'replace').decode('latin-1')
                    c.drawString(s.get('x', 60) * scale, y, safe)
                    y -= size * 1.3
                continue
            try:
                c.setStrokeColor(HexColor(s.get('color', '#1c1e3a')))
            except ValueError:
                c.setStrokeColor(HexColor('#1c1e3a'))
            c.setLineWidth(max(1, s.get('width', 3) * scale))
            c.setLineCap(1)
            c.setLineJoin(1)

            kind = s.get('type')
            if kind == 'line':
                x1, y1 = s.get('x1', 0) * scale, page_h - s.get('y1', 0) * scale
                x2, y2 = s.get('x2', 0) * scale, page_h - s.get('y2', 0) * scale
                c.line(x1, y1, x2, y2)
                if s.get('arrow'):
                    # strelka uchi — yo'nalish bo'ylab ikki qanot
                    import math as _math
                    ang = _math.atan2(y2 - y1, x2 - x1)
                    size = max(6, s.get('width', 3) * scale * 3)
                    for da in (2.6, -2.6):
                        c.line(
                            x2, y2,
                            x2 + size * _math.cos(ang + da),
                            y2 + size * _math.sin(ang + da),
                        )
                continue
            if kind == 'rect':
                c.rect(
                    s.get('x', 0) * scale,
                    page_h - (s.get('y', 0) + s.get('h', 0)) * scale,
                    s.get('w', 0) * scale, s.get('h', 0) * scale,
                    stroke=1, fill=0,
                )
                continue
            if kind == 'ellipse':
                x0 = s.get('x', 0) * scale
                y0 = page_h - (s.get('y', 0) + s.get('h', 0)) * scale
                c.ellipse(x0, y0, x0 + s.get('w', 0) * scale, y0 + s.get('h', 0) * scale)
                continue

            p = c.beginPath()
            pts = s.get('points') or []
            if len(pts) < 2:
                continue
            # Marker shaffofligi (highlighter)
            opacity = s.get('opacity')
            if opacity:
                c.setStrokeAlpha(float(opacity))
            # PDF koordinatalari pastdan yuqoriga — y ni ag'daramiz
            p.moveTo(pts[0][0] * scale, page_h - pts[0][1] * scale)
            for x, y in pts[1:]:
                p.lineTo(x * scale, page_h - y * scale)
            c.drawPath(p, stroke=1, fill=0)
            if opacity:
                c.setStrokeAlpha(1)
        c.showPage()
    c.save()
    path.replace(target)
    return target


def fresh_pdf(lesson: Lesson):
    """Doska PDF'i: tayyor fayl doskaning oxirgi o'zgarishidan yangi bo'lsa o'sha, aks holda qayta yasaladi. Bo'sh doska -> 404."""
    path = _pdf_path(lesson)
    changed = lesson.board_sheets.aggregate(at=Max('updated_at'))['at']
    if path.exists() and (changed is None or path.stat().st_mtime >= changed.timestamp()):
        return path
    path = generate_pdf(lesson)
    if path is None:
        raise NotFound(_("Doska bo'sh — PDF yo'q."))
    return path


@transaction.atomic  # xabar, biriktirma qatori va xona vaqti birga saqlanadi
def publish_board_pdf(lesson: Lesson):
    """finish_lesson'dan chaqiriladi: PDF yaratib, guruh chatga FAYL sifatida tashlaydi
    (nusxa ko'chirish/yuklab olishdan himoyalangan — faqat platforma ichida ochiladi).

    Doska bo'sh bo'lsa jim o'tadi; xato dars yakunlashni to'xtatmasligi kerak.
    """
    path = generate_pdf(lesson)
    if path is None:
        return None
    from django.core.files import File

    from apps.chat import realtime
    from apps.chat import services as chat_services
    from apps.chat.models import Message, MessageAttachment

    room = chat_services.ensure_course_room(lesson.course)
    msg = Message(
        room=room,
        sender=lesson.course.teacher,
        text=f'📋 "{lesson.title or lesson.course.title}" doskasi',
        kind=Message.Kind.SYSTEM,
        system_key='board_ready',
        system_params={'lesson_title': lesson.title or lesson.course.title},
    )
    with open(path, 'rb') as f:
        msg.file.save(f'doska_{lesson.id}.pdf', File(f), save=False)
    msg.message_type = Message.Type.FILE
    msg.file_name = f'doska_{lesson.id}.pdf'
    msg.file_type = 'application/pdf'
    msg.file_size = msg.file.size
    msg.save()
    # Chatdagi "Fayllar" ro'yxatida ham ko'rinishi uchun biriktirma qatori
    MessageAttachment.objects.create(
        message=msg, file=msg.file.name, name=msg.file_name, mime='application/pdf', size=msg.file_size, order=0,
    )
    room.save(update_fields=['updated_at'])
    # send_message bilan bir xil: WebSocket'ga darhol tarqatamiz.
    transaction.on_commit(lambda: realtime.broadcast_message(msg))
    return msg


def solve_formula(*, user: User, lesson_id, expr: str) -> dict:
    """Photomath uslubi: formulani avtomatik yechish/soddalashtirish (SymPy).

    FAQAT matematika kurslarida — boshqa fanlarda bu vosita mavjud emas.
    """
    lesson = _get_lesson(lesson_id)
    if not can_view(user, lesson):
        raise PermissionDenied(not_open_reason(user, lesson) or _("Ruxsat yo'q."))
    if not is_math_lesson(lesson):
        raise ValidationError({'expr': (
            _('Formula yechuvchi faqat matematika kurslarida ishlaydi.')
        )})
    from .math_solver import MathError, solve_math
    try:
        return solve_math(expr)
    except MathError as exc:
        raise ValidationError({'expr': str(exc)})


def pdf_file(*, user: User, lesson_id):
    lesson = _get_lesson(lesson_id)
    if not can_view(user, lesson):
        raise PermissionDenied(not_open_reason(user, lesson) or _("Ruxsat yo'q."))
    return fresh_pdf(lesson)
