# Joriy admin va chiqish

Panelga kirgan admin ma'lumoti va chiqish.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/me` | `user.manage` | `{id, name, avatarUrl, role}` |
| POST | `/api/admin/v1/auth/logout` | `user.manage` | `{refresh, device_id?}` -> `204` |

## Kirish

Kirish asosiy API orqali: [Kirish (login)](../auth/kirish.md).

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
