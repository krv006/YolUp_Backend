# Fayldan import va shablon

Word, Excel yoki JSON fayldan test yaratish; tayyor shablon.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/quizzes/import/` | `quiz.create` + xizmat | multipart `file` (`.docx`, `.xlsx` yoki `.json`: test yaratish xizmati eksporti) |
| GET | `/api/v1/quizzes/template/?type=docx\|xlsx&count=` | `quiz.create` | Shablon fayl |

## Preview va qoralama

Import endpointlari avval **preview** (`200`) qaytaradi; `topic` (+ `course` yoki `subject`, `title`) bilan yuborilsa qoralama test yaratadi (`201`, `warnings` bilan).

## Test yaratish xizmati

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Fayl yo'q, turi yoki hajmi mos emas, o'qilmadi yoki savol topilmadi; shablon turi `docx` yoki `xlsx` emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `permission_denied`: test yaratish xizmati yoqilmagan (`me.can_create_tests`) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
