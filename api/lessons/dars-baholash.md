# Darsni baholash

O'quvchi tugagan darsga baho qo'yadi. Baho faqat darsda **qatnashgan** (darsga kirgan) o'quvchiga ruxsat etiladi; kelmagan o'quvchi baholay olmaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/lessons/<id>/rate/` | `lesson.rate` | `{stars: 1-5, description?}` -> `201` yoki `200` |
| GET | `/api/v1/lessons/<id>/ratings/` | kirgan | Kurs o'qituvchisi va admin — hamma baholar; o'quvchi — faqat o'zi qo'ygan baho; ota-ona — tasdiqlangan farzandlariniki (2026-12-06) |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Faqat tugagan darsga baho berish mumkin |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Siz bu guruhga yozilmagansiz; **darsda qatnashmagan o'quvchi** ("Faqat darsda qatnashgan o'quvchi darsni baholay oladi.") |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
