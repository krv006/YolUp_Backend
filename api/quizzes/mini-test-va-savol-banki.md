# Xatolar bo'yicha mini test va savol bankidan test

Mavjud natija yoki bankdan tez test yig'ish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/quizzes/ai-generate/mini/` | `quiz.create` + xizmat | `{quiz_id, wrong_question_ids}` (1-30 ta) -> `202` |
| POST | `/api/v1/quizzes/ai-generate/bank/` | `quiz.create` + xizmat | `{topic, count?, course?, title?}` -> `201` |

Mini test guruhga biriktirilmagan o'z testingizdan ham yaratiladi (2026-12-22).

## Test yaratish xizmati

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `quiz_id` yo'q; `wrong_question_ids` 1-30 ta emas yoki testda yo'q; mavzu bo'sh; bankda mos savol yo'q |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `permission_denied`: test yaratish xizmati yoqilmagan (`me.can_create_tests`); Test sizning guruhingizniki emas |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
