# O'qituvchi obunasi va to'lovlari

Obunani ko'rish, tarifga o'tkazish, uzaytirish, eslatma va tarix.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/teachers/<id>/subscription` | `user.manage` | |
| POST | `/api/admin/v1/teachers/<id>/move-plan` | `user.manage` | `{planId: start \| pro \| business, months: 1 \| 3 \| 6}`: obuna bugundan boshlanadi |
| POST | `/api/admin/v1/teachers/<id>/extend-trial` | `user.manage` | `{days: 1-365}`; faqat demo, aks holda `409` |
| POST | `/api/admin/v1/teachers/<id>/extend-subscription` | `user.manage` | `{months: 1 \| 3 \| 6}`; muddat tugamagan bo'lsa tugash kunidan, tugagan bo'lsa bugundan; demo uchun `409` |
| POST | `/api/admin/v1/teachers/<id>/payment-reminder` | `user.manage` | `204` |
| GET | `/api/admin/v1/teachers/<id>/payments` | `user.manage` | `[{id, planId, amount, months, paidAt, kind}]`, yangisi birinchi |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `planId`, `months` yoki `days` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | O'qituvchi topilmadi |
| 409 | `conflict`: amal joriy tarifga mos emas (demo yoki pullik) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
