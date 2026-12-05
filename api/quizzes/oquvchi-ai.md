# O'quvchi AI yordamchisi

Xato javobni tushuntirish va mashq savollari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/ai/student/explain/` | `quiz.attempt` | `{question, wrong_answer?, correct_answer?, language?}` -> `{explanation, tip, used, limit}` |
| POST | `/api/v1/ai/student/practice/` | `quiz.attempt` | `{topic, count?, material?, language?}` -> `{questions: [{text, options, correct_index, explanation}], used, limit}` |

## Chegara

Kunlik so'rov chegarasi bor (`used`, `limit`).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Savol yoki mavzu bo'sh; AI o'chirilgan yoki hozir javob bermayapti |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 429 | Kunlik AI so'rovlari tugagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
