# Material papkalari

Guruh va dars bo'yicha papka tuzilmasi, doska PDF'i.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/materials/courses/` | kirgan | Guruh papkalari: `[{id, title, kind, subject, file_count, recording_count, board_count}]` |
| GET | `/api/v1/materials/courses/<course_id>/lessons/` | guruhni ko'ra oladigan | `{course, general {available, file_count}, lessons [{id, title, starts_at, status, file_count, upload_count, has_recording, has_board}]}` |
| GET | `/api/v1/materials/lessons/<lesson_id>/` | guruhni ko'ra oladigan | Dars papkasi: fayllar, yozuv, doska PDF'i |
| GET | `/api/v1/materials/lessons/<lesson_id>/board.pdf` | guruhni ko'ra oladigan | Oxirida `/` yo'q |

## "Umumiy" papka

**"Umumiy" papka** (darssiz fayllar va chatga yuborilgan fayllar) faqat o'qituvchi va adminga ochiq. O'quvchi va ota-onada `general.available: false`; tugmani yashiring.

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Materiallarni ko'rish huquqi yo'q |
| 404 | Guruh yoki dars topilmadi; doska bo'sh (PDF yo'q) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
