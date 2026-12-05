# Imtihon eslatmasi

Foydalanuvchi o'zi uchun eslatma qo'yadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/exams/<id>/reminder/` | `exam.view` | `{minutes_before?}` |
| DELETE | `/api/v1/exams/<id>/reminder/` | `exam.view` | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Faqat boshlanmagan imtihonga |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Imtihon topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
