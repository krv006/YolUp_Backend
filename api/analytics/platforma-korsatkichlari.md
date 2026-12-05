# Platforma ko'rsatkichlari

Admin uchun umumiy xulosa va dinamika.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/analytics/dashboard/summary/` | `audit.view` | Platforma ko'rsatkichlari |
| GET | `/api/v1/analytics/dashboard/trends/?period=day\|week\|month\|year` | `audit.view` | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `period` `day`, `week`, `month`, `year` emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
