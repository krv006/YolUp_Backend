# O'z statistikasi

O'qituvchi va o'quvchining ko'rsatkichlari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/analytics/me/` | `stats.view_own` | O'z statistikasi |
| GET | `/api/v1/analytics/me/trends/?period=` | `stats.view_own` | |

O'quvchida test o'rtachasi (`avg_percentage`, `courses[].test_avg`, trenddagi `quiz_avg_score`) har testning **eng so'nggi urinishidan** hisoblanadi, `attempt_count` esa hamma urinishlar (2026-12-24).

Qayta topshirilgan vazifada baho **oxirgi** topshiriqdan, "o'z vaqtida" ko'rsatkichi esa **birinchisidan** olinadi. O'qituvchi davomatida guruhdan chiqqan o'quvchilar sanalmaydi (2026-12-22).

## `recent_attempts[]`

`quiz_id, quiz_title, topic, attempt_number, course_title, score, max_score, percentage, taken_at`.

- `quiz_title` doim to'ldirilgan va bitta guruhda takrorlanmaydi: nomsiz testda mavzu, takror nomda "Algebra (2)".
- `attempt_number`: shu testning nechanchi urinishi. Bir test bir necha marta yechilgan bo'lsa "2-urinish" deb ko'rsating.
- Qatorni bosganda test tafsiloti: `GET /api/v1/quizzes/<quiz_id>/` va `/api/v1/quizzes/<quiz_id>/attempts/` ([natijalar](../quizzes/natijalar.md)).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `period` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat o'qituvchi va o'quvchi uchun |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
