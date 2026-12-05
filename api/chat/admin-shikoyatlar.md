# Admin: chat shikoyatlari

Shikoyatlarni ko'rib chiqish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/admin/reports/?status=open\|resolved\|dismissed` | `user.manage` | Chat shikoyatlari |
| GET | `/api/v1/admin/reports/<id>/` | `user.manage` | |
| POST | `/api/v1/admin/reports/<id>/resolve/` | `user.manage` | |
| POST | `/api/v1/admin/reports/<id>/dismiss/` | `user.manage` | |
| POST | `/api/v1/admin/reports/<id>/unblock/` | `user.manage` | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `status` qiymati noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Shikoyat topilmadi |

## Bog'liq hujjatlar

- [Foydalanuvchi shikoyati](shikoyat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
