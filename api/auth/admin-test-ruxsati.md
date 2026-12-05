# Admin: test yaratish xizmatini yoqish

Foydalanuvchiga test yaratish xizmatini yoqish yoki o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| PATCH | `/api/v1/admin/users/<id>/test-access/` | `user.manage` | `{enabled}`: test yaratish xizmati |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `enabled` true yoki false emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | O'qituvchi topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
