"""Chat fayllarini platforma ichida ko'rish (2026-12-05): brauzer o'zi ochmaydigan hujjatlar JSON ko'rinishida.

- CSV, XLSX -> jadval: `{kind: "table", columns, rows, total_rows, truncated, sheets?}`
- TXT, MD, DOCX -> matn: `{kind: "text", text, truncated}`

Fayl yuklab olinmaydi ("Fayl faqat platforma ichida ko'riladi"): mijoz shu javobni o'zi chizadi.
Hajm chegaralari katta faylda ham javob tez va kichik bo'lishi uchun.
"""
import csv
import io
from datetime import date, datetime, time

from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException

MAX_ROWS = 500  # ko'rsatiladigan qatorlar (sarlavhasiz)
MAX_COLS = 50
MAX_CELL = 500  # bitta katakdagi belgilar
MAX_TEXT = 200_000  # matn ko'rinishidagi belgilar
MAX_READ = 5 * 1024 * 1024  # CSV/TXT dan o'qiladigan baytlar

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
KINDS = {'text/csv': 'table', XLSX: 'table', 'text/plain': 'text', 'text/markdown': 'text', DOCX: 'text'}


class PreviewUnavailable(APIException):
    status_code = 400
    default_code = 'preview_unavailable'
    default_detail = _("Bu turdagi faylni platforma ichida ko'rib bo'lmaydi.")


class PreviewFailed(APIException):
    status_code = 400
    default_code = 'preview_failed'
    default_detail = _("Faylni o'qib bo'lmadi: u buzilgan yoki formati noto'g'ri.")


def kind_for(mime: str) -> str | None:
    """`table` | `text` | `None` (ko'rib bo'lmaydi)."""
    return KINDS.get((mime or '').split(';')[0].strip().lower())


def build(field_file, mime: str) -> dict:
    kind = kind_for(mime)
    if kind is None:
        raise PreviewUnavailable()
    base = (mime or '').split(';')[0].strip().lower()
    try:
        with field_file.open('rb') as handle:
            if base == 'text/csv':
                return _csv(handle.read(MAX_READ + 1))
            if base == XLSX:
                return _xlsx(handle)
            if base == DOCX:
                return _docx(handle)
            return _text(handle.read(MAX_READ + 1))
    except (PreviewUnavailable, PreviewFailed):
        raise
    except Exception as exc:  # noqa: BLE001 — buzilgan fayl 500 bo'lmasin
        raise PreviewFailed() from exc


def _decode(raw: bytes) -> str:
    """UTF-8 (BOM bilan ham), keyin Excel'ning kirill kodirovkasi (cp1251), oxirida latin-1."""
    for encoding in ('utf-8-sig', 'cp1251'):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode('latin-1')


def _cell(value) -> str:
    if value is None:
        return ''
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)[:MAX_CELL]


def _table(rows_iter, extra=None) -> dict:
    columns, rows, total, truncated = [], [], 0, False
    for index, row in enumerate(rows_iter):
        cells = [_cell(v) for v in row]
        while cells and cells[-1] == '':
            cells.pop()
        if index == 0:
            columns = cells[:MAX_COLS]
            truncated = len(cells) > MAX_COLS
            continue
        if not cells:
            continue
        total += 1
        if len(rows) < MAX_ROWS:
            truncated = truncated or len(cells) > MAX_COLS
            rows.append(cells[:MAX_COLS])
        else:
            truncated = True
    width = max([len(columns), *(len(r) for r in rows)] or [0])
    columns = columns + [''] * (width - len(columns))
    rows = [r + [''] * (width - len(r)) for r in rows]
    return {'kind': 'table', 'columns': columns, 'rows': rows, 'total_rows': total, 'truncated': truncated, **(extra or {})}


def _csv(raw: bytes) -> dict:
    cut = len(raw) > MAX_READ
    text = _decode(raw[:MAX_READ])
    if cut:  # oxirgi to'liq bo'lmagan qatorni tashlaymiz
        text = text[: text.rfind('\n') + 1] or text
    try:
        dialect = csv.Sniffer().sniff(text[:20_000], delimiters=',;\t|')
    except csv.Error:
        dialect = csv.excel
    result = _table(csv.reader(io.StringIO(text), dialect))
    if cut:
        result['truncated'] = True
    return result


def _xlsx(handle) -> dict:
    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(handle.read()), read_only=True, data_only=True)
    try:
        sheet = book.worksheets[0]
        return _table(sheet.iter_rows(values_only=True), {'sheets': book.sheetnames, 'sheet': sheet.title})
    finally:
        book.close()


def _limited_text(text: str, cut: bool = False) -> dict:
    return {'kind': 'text', 'text': text[:MAX_TEXT], 'truncated': cut or len(text) > MAX_TEXT}


def _text(raw: bytes) -> dict:
    return _limited_text(_decode(raw[:MAX_READ]), len(raw) > MAX_READ)


def _docx(handle) -> dict:
    from docx import Document

    document = Document(io.BytesIO(handle.read()))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        parts.append('')
        parts.extend('\t'.join(cell.text for cell in row.cells) for row in table.rows)
    return _limited_text('\n'.join(parts).strip())
