# Test natijalari

Urinishlar, yechmaganlar, savollar statistikasi, eksport va guruhga ulashish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/quizzes/<id>/attempts/?include=answers` | `quiz.view` | Urinishlar |
| GET | `/api/v1/quizzes/<id>/attempts/export/?type=xlsx\|csv` | `quiz.create` | |
| GET | `/api/v1/quizzes/<id>/not-attempted/` | `quiz.create` | Yechmaganlar |
| GET | `/api/v1/quizzes/<id>/stats/` | `quiz.view` | `[{question_id, order, label, wrong_rate, attempts_count}]` |
| POST | `/api/v1/quizzes/<id>/share-results/` | `quiz.create` | `{to, parents?}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `to` hozircha faqat `group_chat`; testni hali hech kim topshirmagan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Test sizga tegishli emas yoki statistikani ko'rish huquqi yo'q |
| 404 | Test topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
