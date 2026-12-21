# Doskani PDF qilish va chatga yuborish

Dars davomida doskani yuklab olish yoki guruh chatiga yuborish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/board/<lesson_id>/pdf/` | `room.token` | PDF |
| POST | `/api/v1/board/<lesson_id>/send-to-chat/` | `room.moderate` | `201 {message_id}` |

PDF doskaning oxirgi holatini ko'rsatadi: doska o'zgargan bo'lsa fayl qayta yasaladi. Materiallardagi doska fayli ham shunday (2026-12-22).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Doska bo'sh |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Ruxsat yo'q; chatga faqat guruh o'qituvchisi yuboradi |
| 404 | Dars topilmadi yoki doska bo'sh (PDF yo'q) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
