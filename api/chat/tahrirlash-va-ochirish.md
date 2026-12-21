# Xabarni tahrirlash va o'chirish

O'z xabarini tahrirlash, o'zida yoki hammada o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| PATCH | `/api/v1/chat/messages/<id>/` | `chat.use`, xabar egasi | `{text?, allow_download?}`. `allow_download`: [faylni boshqalar saqlay oladimi](yuklab-olish-ruxsati.md) |
| DELETE | `/api/v1/chat/messages/<id>/?scope=me\|everyone` | `chat.use`, xona a'zosi | |
| POST | `/api/v1/chat/messages/bulk-delete/` | `chat.use`, xona a'zosi | `{message_ids \| ids, scope: me \| everyone}` -> `{deleted}` |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

Tahrirlash tugmasini xabardagi `capabilities` bo'yicha ko'rsating: yozish huquqi yo'qolsa eski xabarni ham tahrirlab bo'lmaydi (2026-12-22).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Bu turdagi xabar tahrirlanmaydi; matn bo'sh; `scope` `me` yoki `everyone` emas; ro'yxat bo'sh yoki 100 tadan ko'p |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat o'z xabaringizni tahrirlaysiz; hamma uchun o'chirish huquqi yo'q; xonaga yozish huquqi hozir yo'q (bloklangan yoki spam chat) |
| 404 | Xabar topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
