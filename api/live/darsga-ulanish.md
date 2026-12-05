# Jonli darsga ulanish

Xona tokeni olish, chiqish va xonadagilar.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/token/` | `room.token` | `{lesson_id}` -> `{token, url, room, is_teacher, join_delay_ms, open_mic, open_camera}` |
| POST | `/api/v1/live/leave/` | `room.leave` | `{lesson_id}` -> `{updated}` |
| GET | `/api/v1/live/lesson/<lesson_id>/presence/` | `room.token` | `{count, avatars}` |

## Qoidalar

Video aloqa LiveKit orqali: backend token va server manzilini beradi, mijoz LiveKit SDK bilan ulanadi.

- O'quvchi darsga faqat o'qituvchi boshlagandan keyin kira oladi.
- `join_delay_ms > 0` bo'lsa ulanishdan oldin shuncha kuting va foydalanuvchiga "Navbatda" holatini ko'rsating.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Dars tugagan yoki bekor qilingan; dars hali boshlanmagan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Darsga kirish huquqi yo'q yoki chetlatilgansiz |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
