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

Tarif limitlari hisobot va ogohlantirish uchun.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Noma'lum tarif; narx yoki limit qiymati noto'g'ri; `trialDays` faqat demo uchun |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Tarif topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
