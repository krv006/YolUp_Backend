# Panel: support murojaatlari

Murojaatlar, javob va yopish.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/support/tickets` | `user.manage` | |
| POST | `/api/admin/v1/support/tickets/<id>/replies` | `user.manage` | JSON `{text}` yoki multipart `text` + `attachments` (rasm, PDF, ovozli xabar: webm, ogg, mp3, m4a, wav). Yopilgan murojaatga `409` |
| POST | `/api/admin/v1/support/tickets/<id>/close` | `user.manage` | |

## Matn uzunligi

Javob matni 5000 belgidan uzun bo'lsa saqlanmaydi: `400`, `details.text`. Ilgari matn jim qirqilardi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Javob bo'sh yoki fayl mos emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Murojaat topilmadi |
| 409 | `conflict`: yopilgan murojaat |

## Real vaqt

Panel `ws/notifications/` ga ulansa, har bir murojaat o'zgarishi `{"type": "supportTicket", "reason", "ticket"}` bo'lib keladi (`ticket` — shu ro'yxat elementi bilan bir xil). Batafsil: [Murojaatlar real vaqtda](../support/real-vaqt.md).

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
