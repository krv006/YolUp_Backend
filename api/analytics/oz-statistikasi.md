# O'z statistikasi

O'qituvchi va o'quvchining ko'rsatkichlari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/analytics/me/` | `stats.view_own` | O'z statistikasi |
| GET | `/api/v1/analytics/me/trends/?period=` | `stats.view_own` | |

Qayta topshirilgan vazifada baho **oxirgi** topshiriqdan, "o'z vaqtida" ko'rsatkichi esa **birinchisidan** olinadi. O'qituvchi davomatida guruhdan chiqqan o'quvchilar sanalmaydi (2026-12-22).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `period` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat o'qituvchi va o'quvchi uchun |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
