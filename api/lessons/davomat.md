# Davomat

Davomat yozuvlari, o'qituvchi izohi va guruh bo'yicha xulosa.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/attendance/?lesson=&student=&course=&from=&to=` | `attendance.view` | Sahifalangan |
| GET | `/api/v1/attendance/<id>/` | `attendance.view` | |
| PATCH | `/api/v1/attendance/<id>/` | shu dars o'qituvchisi | `{teacher_note? (2000 gacha), late_reason? (200 gacha)}` |
| GET | `/api/v1/courses/<id>/attendance/summary/?range=all\|30d\|month` | `attendance.view` | |

## Maydonlar

Maydonlar: `id, lesson, lesson_title, student, joined_at, left_at, minutes, attention_total, attention_answered, focus_exits, focus, focus_alert, focus_percent, teacher_note, late_reason`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `range` noto'g'ri; o'zgartirib bo'lmaydigan maydon yuborilgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Izohni faqat shu dars o'qituvchisi qo'shadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
