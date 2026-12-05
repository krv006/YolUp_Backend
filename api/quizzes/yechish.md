# Testni yechish

O'quvchi testni boshlaydi, qoralama saqlaydi va javob topshiradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/quizzes/<id>/start/` | `quiz.attempt` | `{started_at, ends_at, time_limit_minutes, attempts_used, attempts_left, question_count}` |
| GET | `/api/v1/quizzes/<id>/draft/` | `quiz.attempt` | Qoralama javoblar |
| PUT | `/api/v1/quizzes/<id>/draft/` | `quiz.attempt` | `{answers, elapsed_seconds}` |
| DELETE | `/api/v1/quizzes/<id>/draft/` | `quiz.attempt` | |
| POST | `/api/v1/quizzes/<id>/attempts/` | `quiz.attempt` | `{answers: [{question, selected_option \| selected_options \| value_bool \| value_text \| pairs \| order \| blanks}], duration_seconds?}` -> `201` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Urinishlar tugagan; vaqt tugagan yoki test boshlanmagan; savol testga tegishli emas yoki takrorlangan; `answers` ro'yxati 500 tadan ko'p |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruhga yozilmagansiz yoki test sizga berilmagan |
| 404 | Test topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
