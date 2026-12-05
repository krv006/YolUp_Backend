# Testni guruhga berish va auditoriya

Testni nusxalab guruhga berish va kimlar yechishini tanlash.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/quizzes/<id>/assign/` | `quiz.create` + xizmat | Guruhga nusxalab berish: `{course, opens_at?, due_at?, student_ids?, time_limit_minutes?, max_attempts?, questions_per_attempt?}` -> `201` nusxa. Asl test o'zgarmaydi |
| GET | `/api/v1/quizzes/<id>/audience/` | `quiz.create` | `{restricted, total, assigned_count, students: [{id, name, username, avatar_url, assigned, can_attend, attempted}]}` |
| PUT | `/api/v1/quizzes/<id>/audience/` | `quiz.create` | `{student_ids}` |

## Test yaratish xizmati

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Testda savol yo'q; guruhsiz test o'quvchilarga ajratilmaydi; o'quvchi guruhda emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `permission_denied`: test yaratish xizmati yoqilmagan (`me.can_create_tests`); Test yoki guruh sizga tegishli emas |
| 404 | Test topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
