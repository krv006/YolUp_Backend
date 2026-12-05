# Oylik to'lov belgilari

O'qituvchi o'quvchining oylik to'lovini belgilaydi yoki belgini olib tashlaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| PUT | `/api/v1/courses/<id>/students/<student_id>/payments/<YYYY-MM>/` | `course.edit` | `{amount?, note?}`: oylik to'lovni belgilash |
| DELETE | `/api/v1/courses/<id>/students/<student_id>/payments/<YYYY-MM>/` | `course.edit` | |

## Eslatma

Guruh javobidagi `monthly_fee, payment_day, payment_reminder_days, unpaid_count, overdue_count` maydonlari shu bo'limga tegishli ([guruhlar](guruhlar.md)).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Summa 0 dan 1 000 000 000 gacha butun son emas; izoh 200 belgidan uzun; oy formati noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat shu guruh o'qituvchisi |
| 404 | O'quvchi guruhda topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
