# Dars eslatmasi

Foydalanuvchi o'zi uchun dars oldidan eslatma qo'yadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/lessons/<id>/reminder/` | kirgan | `{minutes_before?: 1-1440}` |
| DELETE | `/api/v1/lessons/<id>/reminder/` | kirgan | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Faqat boshlanmagan darsga; `minutes_before` 1-1440 butun son emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 404 | Dars topilmadi |

## Eslatma matni

Eslatmada darsgacha haqiqatan qolgan vaqt yoziladi ("12 daqiqadan keyin", "2 soatdan keyin"), rejadagi oraliq emas. Matnni ilovada qayta hisoblamang. Profildagi `lesson_reminder_minutes` 0-1440 oralig'ida.

## Qachon yuborilmaydi (2026-12-23)

Guruhdan chiqqan (yoki guruhi arxivlangan) odamga eslatma bormaydi, uning shaxsiy eslatmasi o'chiriladi.

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
