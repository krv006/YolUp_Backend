# O'qituvchilar ro'yxati va statistikasi

Ro'yxat, statistika va test yaratish ruxsati.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/teachers/roster` | `user.manage` | |
| GET | `/api/admin/v1/teachers/<id>/stats` | `user.manage` | Jumladan `attendanceRate, homeworkSubmitRate, testsCreated` |
| PATCH | `/api/admin/v1/teachers/<id>/test-creation` | `user.manage` | `{enabled}` -> `{name, enabled}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `enabled` bool emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | O'qituvchi topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
