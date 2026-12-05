# O'zlashtirish hisoboti

Fanlar bo'yicha topshirish foizi va o'rtacha ball.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/homework/report/?student_id=` | `homework.view` | Fanlar bo'yicha o'zlashtirish hisoboti. O'quvchi `student_id` siz, ota-ona farzand id bilan |

## Javob maydonlari

`student_id, subjects [{course_id, course_title, subject, assignments_total, assignments_submitted, completion_pct, avg_score}], overall {assignments_total, assignments_submitted, completion_pct, avg_score}`.

O'rtacha ballga faqat tasdiqlangan topshiriqlar kiradi; qayta topshirilgan vazifada eng so'nggisi hisoblanadi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `student_id` majburiy (o'quvchi bo'lmagan chaqiruvchi) |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Bu o'quvchining hisobotini ko'rish huquqi yo'q |
| 404 | O'quvchi topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
