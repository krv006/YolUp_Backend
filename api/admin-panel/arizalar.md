# O'qituvchi arizalari

Arizani tasdiqlash yoki rad etish.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/admin/v1/teacher-applicants/<id>/approve` | `user.manage` | Arizani tasdiqlash |
| POST | `/api/admin/v1/teacher-applicants/<id>/reject` | `user.manage` | `{reason?}` (500 belgigacha) -> `204`; tasdiqlangan yoki allaqachon rad etilgan bo'lsa `409` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Sabab matn emas yoki 500 belgidan uzun |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | O'qituvchi topilmadi |
| 409 | `conflict`: allaqachon tasdiqlangan yoki rad etilgan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
