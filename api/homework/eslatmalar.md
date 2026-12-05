# Vazifa eslatmalari

O'qituvchi topshirmaganlarga, ota-ona farzandiga eslatma yuboradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/homework/assignments/<id>/remind/` | `homework.assign` | `{message?, notify_parents?}` -> `{notified}` |
| POST | `/api/v1/homework/assignments/<id>/remind-child/` | `link.view` | `{student}`, soatiga 1 marta (`429`) -> `{last_reminded_at, sent}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Qoralama vazifa; xabar 500 belgidan uzun; eslatma yaqinda yuborilgan; o'quvchi allaqachon topshirgan; `student` yo'q |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi (`remind/`) |
| 404 | Vazifa topilmadi |
| 429 | Farzandga eslatma soatiga bir marta |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
