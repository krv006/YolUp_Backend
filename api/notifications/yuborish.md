# Bildirishnoma yuborish

Admin yoki o'qituvchi xabar yuboradi va natijasini ko'radi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/notifications/send/` | `notification.send` yoki `notification.send_students` | `{description, target_type, user_id?, user_ids? (500 gacha), course_id?, include_parents?, kind?, link_type?, link_id?}` |
| GET | `/api/v1/notifications/sent/` | `notification.send` | Yuborilganlar |
| GET | `/api/v1/notifications/<id>/recipients/` | `notification.send` | Qabul qiluvchilar |

## Qoidalar

`target_type`: `user, users, all, parents_of, course`.

O'qituvchi faqat o'z o'quvchilariga yuboradi; unda `link_type`/`link_id` e'tiborga olinmaydi, `kind` faqat `homework_reminder` yoki `lesson_reminder`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `target_type` noto'g'ri; matn bo'sh; ro'yxat yo'q |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); O'qituvchi faqat o'z o'quvchilari, ota-onalari va guruhiga yubora oladi |
| 404 | Foydalanuvchi, guruh yoki bildirishnoma topilmadi |

## Bog'liq hujjatlar

- [Bildirishnoma WebSocket](../../websocket/bildirishnomalar.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
