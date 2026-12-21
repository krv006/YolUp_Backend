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

## Muddat (`due_at`)

`due_at` o'tgach test **yopiladi**: `start` ham, `attempts` ham `400 quiz_closed` qaytaradi, `GET /api/v1/quizzes/<id>/` da `questions` va `groups` bo'sh.

- Muddatdan **oldin** boshlangan vaqtli urinish o'z taymeri (`ends_at`) tugaguncha yechiladi va topshiriladi.
- Vaqtsiz testda muddatdan keyin faqat bir necha soniyalik tarmoq kechikishi kechiriladi.
- Muddatdan keyin boshlangan urinish testni qayta ochmaydi.
- O'qituvchi `due_at` ni keyinga surib, testni qayta ochishi mumkin.

O'quvchi uchun `is_closed` maydoni (ro'yxatda ham, test sahifasida ham): `true` bo'lsa "Yechish" va "Davom etish" tugmalari ko'rsatilmaydi, ro'yxatdagi `session_ends_at` esa `null`.

## Baholash qoidalari (2026-12-22)

- `numeric`: xatolik chegarasidagi javob to'g'ri (`2 ± 0.1` da `2.1`).
- Matnli javobda o'zbekcha apostrofning hamma ko'rinishi bir xil: `o'`, `o‘`, `oʻ`.
- `ordering`: matni bir xil ikki element o'rin almashsa javob to'g'ri.
- `start` yoki `attempts` bir vaqtda ikki marta yuborilsa ham bitta seans ochiladi va urinishlar chegarasidan oshmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `quiz_closed`: test muddati (`due_at`) o'tgan; urinishlar tugagan; vaqt tugagan yoki test boshlanmagan; savol testga tegishli emas yoki takrorlangan; `answers` ro'yxati 500 tadan ko'p |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruhga yozilmagansiz yoki test sizga berilmagan |
| 404 | Test topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
