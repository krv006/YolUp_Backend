# Admin: sertifikatlarni tekshirish

O'qituvchi sertifikatlarini tasdiqlash yoki rad etish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/admin/certificates/?status=pending\|verified\|rejected\|all` | `user.manage` | |
| POST | `/api/v1/admin/certificates/<id>/verify/` | `user.manage` | |
| POST | `/api/v1/admin/certificates/<id>/reject/` | `user.manage` | `{reason}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Rad etish sababi yozilmagan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Sertifikat topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
