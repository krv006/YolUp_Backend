# Admin: o'qituvchilar

O'qituvchilar ro'yxati, tasdiqlash, statistika va baholar.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/teachers/` | `user.manage` | O'qituvchilar statistikasi |
| GET | `/api/v1/auth/teachers/pending/` | `user.manage` | Tasdiq kutayotganlar |
| GET | `/api/v1/auth/teachers/video-stats/` | `user.manage` | |
| POST | `/api/v1/auth/teachers/<id>/approve/` | `user.manage` | |
| GET | `/api/v1/auth/teachers/<id>/stats/` | `user.manage` | |
| GET | `/api/v1/auth/teachers/<id>/ratings/` | `user.manage` | Sahifalangan baholar + `summary` ([batafsil](oqituvchi-baholari.md#javob)) |

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | O'qituvchi topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
