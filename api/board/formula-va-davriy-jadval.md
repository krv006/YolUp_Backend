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

## Formula cheklovlari (2026-12-23)

- `expr` faqat matematik yozuv: sonlar, o'zgaruvchilar, amallar va matematik funksiyalar.
- Juda katta hisob rad etiladi (`400`): sonda 30 tadan ko'p raqam, daraja ko'rsatkichi 100 dan katta, faktorial 50 dan katta, tenglama yoki integralda daraja 20 dan katta, juda uzun formula.
- Xato matni `error.details` da tayyor keladi, uni foydalanuvchiga ko'rsating.
- Daqiqasiga 20 ta so'rov; undan ko'p bo'lsa `429` ([cheklovlar](../../umumiy/cheklovlar.md)).

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
