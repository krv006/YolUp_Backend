# E'lonlar

E'lon yuborish, qabul qiluvchi qidirish va o'qiganlar.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/announcements` | `user.manage` | |
| POST | `/api/admin/v1/announcements` | `user.manage` | `{audience: {kind: "all"} \| {kind: "user", userId}, text, title? (120 belgigacha)}` -> `201` |
| GET | `/api/admin/v1/announcements/recipients?q=` | `user.manage` | Qabul qiluvchi qidirish |
| GET | `/api/admin/v1/announcements/<id>/readers` | `user.manage` | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Matn bo'sh; sarlavha 120 belgidan uzun; `audience.kind` `all` yoki `user` emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Foydalanuvchi yoki e'lon topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
