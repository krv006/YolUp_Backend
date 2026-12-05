# Reaksiyalar

Xabarga emoji qo'shish va olib tashlash.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/chat/messages/<id>/reactions/` | `chat.use`, xona a'zosi | `{emoji, toggle?}` -> `{reactions}` |
| DELETE | `/api/v1/chat/messages/<id>/reactions/?emoji=` | `chat.use`, xona a'zosi | |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Emoji noto'g'ri yoki xabarda turli emoji chegarasi to'lgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Bu chatga kirish huquqi yo'q |
| 404 | Xabar topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
