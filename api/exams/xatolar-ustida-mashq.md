# Xatolar ustida mashq

O'quvchi imtihondagi xatolari bo'yicha mashq oladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/exams/<id>/mistakes-practice/` | `exam.take` | `{count?, language?}`: xatolar ustida mashq |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Natijalar hali ochilmagan yoki xato savol yo'q |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Imtihon topilmadi |
| 429 | Kunlik AI so'rovlari tugagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
