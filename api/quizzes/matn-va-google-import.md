# Matn, Google Doc va ochiq Google Form'dan import

Havola yoki matndan test yaratish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/quizzes/import-google-doc/` | `quiz.create` + xizmat | `{url}` |
| POST | `/api/v1/quizzes/import-google-form/` | `quiz.create` + xizmat | `{url}` (ochiq havola; to'g'ri javoblarsiz) |
| POST | `/api/v1/quizzes/import-text/` | `quiz.create` + xizmat | `{text}` |

## Preview va qoralama

Import endpointlari avval **preview** (`200`) qaytaradi; `topic` (+ `course` yoki `subject`, `title`) bilan yuborilsa qoralama test yaratadi (`201`, `warnings` bilan).

## Test yaratish xizmati

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Havola yoki matn yo'q; matn juda uzun; savol topilmadi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `permission_denied`: test yaratish xizmati yoqilmagan (`me.can_create_tests`) |

## Bog'liq hujjatlar

- [To'g'ri javoblar bilan import](google-forms-oauth.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
