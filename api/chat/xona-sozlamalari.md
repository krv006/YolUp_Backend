# Xona sozlamalari

Xona rasmi, fayllarni yuklab olish ruxsati, ovozsiz qilish va ro'yxatda qadash.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| PATCH | `/api/v1/chat/rooms/<id>/` | guruh o'qituvchisi yoki kanal egasi | `{allow_downloads: bool}` -> yangilangan xona: [yuklab-olish-ruxsati.md](yuklab-olish-ruxsati.md) |
| PATCH | `/api/v1/chat/rooms/<id>/` | guruh o'qituvchisi | **Eskirgan, ishlatmang.** E'lon rejimi olib tashlangan: `{announcement_mode: true}` -> `400`, `false` -> o'zgarishsiz xona |
| POST, DELETE | `/api/v1/chat/rooms/<id>/image/` | guruh o'qituvchisi yoki kanal egasi | multipart `image`. O'zgarsa a'zolarga [`chat_room_updated`](../../websocket/bildirishnomalar.md) keladi |
| POST, DELETE | `/api/v1/chat/rooms/<id>/mute/` | `chat.use`, xona a'zosi | POST `{until}` |
| POST, DELETE | `/api/v1/chat/rooms/<id>/pin-room/` | `chat.use`, xona a'zosi | Xonani ro'yxat tepasiga qadash |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `allow_downloads` `true` yoki `false` emas; e'lon rejimini yoqishga urinish; rasm fayli yo'q; `until` noto'g'ri yoki o'tgan vaqt |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Rasmni faqat guruh o'qituvchisi yoki kanal egasi o'zgartiradi |
| 404 | Chat topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
