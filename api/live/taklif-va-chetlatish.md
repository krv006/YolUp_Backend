# Darsga taklif va chetlatish

O'quvchini darsga chaqirish, chetlatish va qaytarish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/invite/` | `room.moderate` | `{lesson_id, student_id?}` -> `{invited}` |
| POST | `/api/v1/live/ban/` | `room.moderate` | `{lesson_id, student_id}` -> `{ok, removed}` |
| POST | `/api/v1/live/unban/` | `room.moderate` | `{lesson_id, student_id}` |

## Maydonlar

`ban` javobidagi `removed`: `true` — o'quvchi xonadan chiqarildi (yoki xonada emas edi); `false` — chetlatish saqlandi, lekin video serverga ulanib bo'lmadi, o'quvchi hozircha xonada qolgan bo'lishi mumkin. `false` bo'lsa o'qituvchiga ogohlantirish ko'rsating va `ban` ni qayta yuboring.

## Qoidalar (2026-12-22)

- `invite` faqat jonli darsda ishlaydi (`400`). Chetlatilgan va faolsizlantirilgan o'quvchilar o'tkazib yuboriladi, `invited` haqiqatan yuborilganlar soni.
- Chetlatilgan o'quvchining doska ulanishi `4403` bilan yopiladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Dars jonli emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi |
| 404 | Dars yoki o'quvchi topilmadi; o'quvchi guruhga yozilmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
