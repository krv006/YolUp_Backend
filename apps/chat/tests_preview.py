"""Chat fayllarini platforma ichida ko'rish (2026-12-05): CSV/XLSX jadval, TXT/DOCX matn."""
import io

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.chat import preview

from .tests_v2 import ChatV2Base, pdf_bytes


def xlsx_bytes(rows, extra_sheet=False):
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = 'Baholar'
    for row in rows:
        sheet.append(row)
    if extra_sheet:
        book.create_sheet('Ikkinchi')
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def docx_bytes(paragraphs, table=None):
    from docx import Document

    document = Document()
    for text in paragraphs:
        document.add_paragraph(text)
    if table:
        grid = document.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, value in enumerate(row):
                grid.cell(r, c).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class FilePreviewTests(ChatV2Base):
    def upload(self, name, content, user=None):
        resp = self.api(user or self.teacher).post(
            f'{self.base}/rooms/{self.room.id}/messages/', {'files': [SimpleUploadedFile(name, content)]}, format='multipart',
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()['attachments'][0]

    def open(self, item, user=None):
        return self.api(user or self.student).get(item['preview_url'])

    def test_csv_with_comma(self):
        item = self.upload('skills_uz_ru_en.csv', 'uz,ru,en\nkitob,книга,book\nqalam,ручка,pen\n'.encode('utf-8-sig'))
        self.assertEqual(item['preview_url'], item['url'] + 'preview/')
        body = self.open(item).json()
        self.assertEqual((body['kind'], body['name'], body['mime_type']), ('table', 'skills_uz_ru_en.csv', 'text/csv'))
        self.assertEqual(body['columns'], ['uz', 'ru', 'en'])  # BOM olib tashlangan
        self.assertEqual(body['rows'], [['kitob', 'книга', 'book'], ['qalam', 'ручка', 'pen']])
        self.assertEqual((body['total_rows'], body['truncated']), (2, False))

    def test_csv_from_excel_semicolon_cp1251(self):
        item = self.upload('kategoriyalar.csv', 'id;nomi\n1;Книги\n2;Ручки\n'.encode('cp1251'))
        body = self.open(item).json()
        self.assertEqual(body['columns'], ['id', 'nomi'])
        self.assertEqual(body['rows'], [['1', 'Книги'], ['2', 'Ручки']])

    def test_big_csv_is_cut(self):
        rows = ''.join(f'{i},nom{i}\n' for i in range(preview.MAX_ROWS + 20))
        body = self.open(self.upload('katta.csv', ('id,nom\n' + rows).encode())).json()
        self.assertEqual((len(body['rows']), body['total_rows'], body['truncated']), (preview.MAX_ROWS, preview.MAX_ROWS + 20, True))

    def test_xlsx(self):
        item = self.upload('jadval.xlsx', xlsx_bytes([['Ism', 'Baho'], ['Ali', 5], ['Vali', 4.5], [None, None]], extra_sheet=True))
        body = self.open(item).json()
        self.assertEqual((body['kind'], body['sheet'], body['sheets']), ('table', 'Baholar', ['Baholar', 'Ikkinchi']))
        self.assertEqual((body['columns'], body['rows']), (['Ism', 'Baho'], [['Ali', '5'], ['Vali', '4.5']]))

    def test_txt_and_docx_are_text(self):
        body = self.open(self.upload('eslatma.txt', 'Salom\nDunyo'.encode())).json()
        self.assertEqual((body['kind'], body['text'], body['truncated']), ('text', 'Salom\nDunyo', False))
        body = self.open(self.upload('reja.docx', docx_bytes(['1-dars', 'Mavzu'], table=[['A', 'B']]))).json()
        self.assertEqual(body['kind'], 'text')
        self.assertEqual(body['text'], '1-dars\nMavzu\n\nA\tB')

    def test_markdown_is_text(self):
        body = self.open(self.upload('reja.md', '# Reja\n- 1-dars'.encode())).json()
        self.assertEqual((body['kind'], body['text']), ('text', '# Reja\n- 1-dars'))

    def test_other_types_have_no_preview(self):
        item = self.upload('uy.pdf', pdf_bytes(1))
        self.assertIsNone(item['preview_url'])  # PDF, rasm, video brauzerning o'zida ochiladi
        resp = self.api(self.student).get(item['url'] + 'preview/')
        self.assertEqual((resp.status_code, resp.json()['error']['code']), (400, 'preview_unavailable'))

    def test_broken_file(self):
        resp = self.open(self.upload('buzuq.xlsx', b'PK\x03\x04buzuq'))
        self.assertEqual((resp.status_code, resp.json()['error']['code']), (400, 'preview_failed'))

    def test_only_members_and_not_deleted(self):
        item = self.upload('a.csv', b'x,y\n1,2\n')
        self.assertEqual(self.open(item, self.stranger).status_code, 403)
        from apps.chat.models import MessageAttachment
        from django.utils import timezone

        MessageAttachment.objects.get(pk=item['id']).message.__class__.objects.filter(
            files__id=item['id']).update(deleted_at=timezone.now())
        self.assertEqual(self.open(item).status_code, 404)

    def test_files_tab_and_legacy_url(self):
        item = self.upload('a.csv', b'x,y\n1,2\n')
        rows = self.api(self.teacher).get(f'{self.base}/rooms/{self.room.id}/attachments/?kind=file').json()['results']
        self.assertEqual(rows[0]['preview_url'], item['preview_url'])
        message_id = rows[0]['message_id']
        legacy = self.api(self.student).get(f'{self.base}/files/{message_id}/preview/')
        self.assertEqual(legacy.status_code, 200, legacy.content)
