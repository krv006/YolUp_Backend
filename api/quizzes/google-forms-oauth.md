# Google Form'ni to'g'ri javoblar bilan import

Forma egasi Google bilan ulanadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/quizzes/google-forms/status/` | `quiz.create` | `{enabled}`; `false` bo'lsa tugmani yashiring |
| POST | `/api/v1/quizzes/google-forms/connect/` | `quiz.create` + xizmat | `{url, nonce}` -> `{auth_url}` |
| GET | `/api/v1/quizzes/google-forms/callback/` | hammaga | Google qaytadigan HTML sahifa (frontend chaqirmaydi) |
| GET | `/api/v1/quizzes/google-forms/result/<nonce>/` | `quiz.create` | `{status: pending \| ready \| error, preview?, error?}` |
| POST | `/api/v1/quizzes/google-forms/result/<nonce>/` | `quiz.create` + xizmat | `{topic, course \| subject, title}` -> `201` qoralama |

## Oqim

Oqim: tasodifiy `nonce` yarating, `connect/` dan kelgan `auth_url` ni alohida oynada oching, so'ng `result/<nonce>/` ni `pending` tugaguncha so'rab turing. `url` formaning **tahrirlash** havolasi bo'lishi kerak (`/forms/d/<id>/edit`). Natija vaqtinchalik saqlanadi (30 daqiqa).

## Test yaratish xizmati

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Google ulanishi sozlanmagan; natija hali tayyor emas yoki muddati tugagan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `permission_denied`: test yaratish xizmati yoqilmagan (`me.can_create_tests`) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
