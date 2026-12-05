# Formula yechuvchi va davriy jadval

Fanga xos doska yordamchilari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/board/<lesson_id>/solve/` | `room.token` | `{expr}`: formulani yechish |
| GET | `/api/v1/board/periodic-table/` | kirgan | Davriy jadval ma'lumoti |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Formula yechuvchi faqat matematika guruhlarida ishlaydi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Ruxsat yo'q |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
