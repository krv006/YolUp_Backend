# Darsga taklif va chetlatish

O'quvchini darsga chaqirish, chetlatish va qaytarish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/invite/` | `room.moderate` | `{lesson_id, student_id?}` -> `{invited}` |
| POST | `/api/v1/live/ban/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/unban/` | `room.moderate` | `{lesson_id, student_id}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi |
| 404 | Dars yoki o'quvchi topilmadi; o'quvchi guruhga yozilmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
