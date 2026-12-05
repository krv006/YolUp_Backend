# Doska sahifalari

Yangi sahifa, nomini o'zgartirish va joriy sahifani belgilash.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/board/<lesson_id>/sheet/` | `room.moderate` | `{title}` -> `201 {index, title}` |
| PATCH | `/api/v1/board/<lesson_id>/sheet/<index>/` | `room.moderate` | `{title}` |
| POST | `/api/v1/board/<lesson_id>/current-sheet/` | dars o'qituvchisi | `{sheet}`: joriy sahifa |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Bunday sahifa yo'q; sahifa raqami son emas; nom matn emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat o'qituvchi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Doska WebSocket](../../websocket/doska.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
