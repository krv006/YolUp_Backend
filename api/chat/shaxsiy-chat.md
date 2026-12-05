# Shaxsiy chat

O'qituvchilar ro'yxati, so'rov yuborish, chat ochish va so'rovga javob.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/chat/rooms/teachers/` | `chat.use` | Yozish mumkin bo'lgan o'qituvchilar |
| POST | `/api/v1/chat/rooms/direct/request/` | o'quvchi yoki ota-ona | `{teacher}` (id yoki login). Ota-ona faqat farzandining o'qituvchilariga yozadi |
| POST | `/api/v1/chat/rooms/direct/open/` | o'qituvchi | `{user_id}`: o'z o'quvchisi yoki uning ota-onasi |
| POST | `/api/v1/chat/rooms/direct/respond/` | shu chat o'qituvchisi | `{room_id, action: accept \| block}` |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `action` `accept` yoki `block` emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); So'rov yuborish yoki ochish huquqi yo'q; so'rov sizga tegishli emas; chat spam sifatida bloklangan |
| 404 | O'qituvchi yoki foydalanuvchi topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
