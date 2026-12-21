# Tariflar

Tarif ko'rinishi, narx va limitlarni o'zgartirish.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/plans/overview` | `user.manage` | |
| PUT | `/api/admin/v1/plans` | `user.manage` | `{<tarif>: {priceMonthly, trialDays (faqat demo; boshqalarda null), limits: {maxStudents, maxGroups, groupSize}}}` -> `204` |
| GET | `/api/admin/v1/plans/<plan_id>/teachers` | `user.manage` | |

## Tarif kalitlari

Tarif kalitlari: `start`, `pro`, `business`, `demo`.

Tarif limitlari hisobot va ogohlantirish uchun. Limit 1 dan 1000000 gacha butun son yoki `null`, `trialDays` 1 dan 365 gacha (2026-12-22).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Noma'lum tarif; narx yoki limit qiymati noto'g'ri; `limits` obyekt emas; `trialDays` faqat demo uchun |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Tarif topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)

## Eslatmalar (2026-12-06)

- `PUT /plans`: `limits` yoki uning ichidagi kalit (`maxStudents`, `maxGroups`, `groupSize`) yuborilmasa, o'sha limit **o'zgarmaydi**. Limitni olib tashlash uchun kalitni aniq `null` bilan yuboring.
- `stats.revenueMonthly` endi faqat to'lovi amaldagi (`activeUntil` o'tmagan) obunalar bo'yicha, umumiy `mrr` bilan bir xil qoida.
- Tarif statistikasi (`teacherCount`, `students`, ...) faqat faol va tasdiqlangan o'qituvchilar bo'yicha sanaladi, dashboard bilan bir xil.
