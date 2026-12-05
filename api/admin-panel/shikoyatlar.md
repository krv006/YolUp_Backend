# Panel: shikoyatlar

Shikoyatlar va qaror.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/complaints` | `user.manage` | Har birida `number` va `chat {kind: private \| group, title}` |
| POST | `/api/admin/v1/complaints/<id>/approve` | `user.manage` | Qaror allaqachon qabul qilingan bo'lsa `409` |
| POST | `/api/admin/v1/complaints/<id>/reject` | `user.manage` | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Shikoyat topilmadi |
| 409 | `conflict`: qaror allaqachon qabul qilingan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
