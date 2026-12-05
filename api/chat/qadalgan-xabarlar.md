# Qadalgan xabarlar

Xonada xabarni qadash va olib tashlash.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST, DELETE | `/api/v1/chat/rooms/<id>/pin/` | `chat.use`, xona a'zosi | POST `{message_id}` |
| GET, POST | `/api/v1/chat/rooms/<id>/pinned/` | `chat.use`, xona a'zosi | Qadalgan xabarlar; POST bilan qadash |
| DELETE | `/api/v1/chat/rooms/<id>/pinned/<message_id>/` | `chat.use`, xona a'zosi | |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Kim qadaydi

Guruh va kanalda faqat o'qituvchi, shaxsiy chatda ikkala tomon (`capabilities.pin`). Bir xonada ko'pi bilan 20 ta.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Xabar bu chatda yo'q; 20 tadan ko'p |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Qadash huquqi yo'q |
| 404 | Xabar topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
