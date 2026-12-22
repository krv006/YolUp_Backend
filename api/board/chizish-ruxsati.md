# O'quvchiga chizish ruxsati

O'qituvchi chizish huquqini beradi va qaytarib oladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/board/<lesson_id>/grant/` | `room.moderate` | `{student_id}` yoki `{student_ids}` yoki `{mode: all \| none}` |
| POST | `/api/v1/board/<lesson_id>/revoke/` | `room.moderate` | `{student_id}` |

## Ruxsat qachon tugaydi (2026-12-22)

O'quvchi quyidagilarning hammasi bajarilsa chizadi: ruxsat berilgan, hali guruhda, darsdan chetlatilmagan, dars tugamagan. Dars tugasa yoki o'quvchi guruhdan chiqsa ruxsat o'z-o'zidan ishlamaydi (`403`), `revoke` yuborish shart emas. O'qituvchi dars tugagach ham tahrirlay oladi.

Ruxsatni dars boshlanishidan oldin berish mumkin, lekin o'quvchi faqat dars jonli bo'lganda chizadi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `student_ids` ro'yxat emas; `mode` `all` yoki `none` emas; ro'yxat ham `mode` ham yo'q |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi |
| 404 | O'quvchi topilmadi yoki guruhda emas |

## Bog'liq hujjatlar

- [Doska WebSocket](../../websocket/doska.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
