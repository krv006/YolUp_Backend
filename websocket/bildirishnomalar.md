# Bildirishnoma WebSocket

Manzil: `wss://<API_DOMENI>/ws/notifications/?token=<access>`. Yo'nalish: asosan serverdan mijozga; mijoz faqat `{"type": "presence", "state": "away" | "active"}` yuboradi ([onlayn-holat.md](onlayn-holat.md)). Ulanish qoidalari: [ulanish.md](ulanish.md).

## Serverdan mijozga

| `type` | Maydonlar | Izoh |
|---|---|---|
| `notification` | `notification` | Yangi bildirishnoma ([bildirishnomalar ro'yxati](../api/notifications/inbox.md) dagi sxema). Jonli yangilanish uchun turlar: `lesson.scheduled` (jadval/darslar ro'yxatini qayta so'rang), `enrollment.requested` (qo'shilish so'rovlari), `homework_submitted` (topshiriqlar sanog'i) |
| `chat_activity` | `room, message_id, sender_id, created_at` | Chatlar ro'yxatini yangilash uchun |
| `chat_room` | `reason, room` | Shaxsiy chat paydo bo'ldi yoki holati o'zgardi. `reason`: `direct_request`, `direct_open`, `direct_accept`, `direct_block`. `room` — `GET /api/v1/chat/rooms/<id>/` bilan bir xil obyekt, qabul qiluvchining o'z ko'rinishida |
| `chat_room_updated` | `room, kind, course_id, title, description, image, allow_downloads` | Guruh, klub yoki kanalning rasmi, nomi, tavsifi yoki yuklab olish ruxsati o'zgardi: chatlar va guruhlar ro'yxatida qiymatlarni almashtiring. `image: null` — rasm olib tashlangan. O'zgartirgan o'qituvchining o'ziga ham keladi |
| `chat_room_deleted` | `room, kind, course_id` | Kurs, klub yoki kanal o'chirildi: `room` ni chatlar ro'yxatidan, `course_id` ni guruhlar ro'yxatidan olib tashlang. `kind`: `course` (klub ham) yoki `channel`; kanalda `course_id: null`. O'chirgan o'qituvchining o'ziga ham keladi |
| `user_updated` | `user {id, username, first_name, last_name, name, role, avatar}` | Foydalanuvchining rasmi, ismi yoki logini o'zgardi. `user.id` bo'yicha hamma ekranda almashtiring; o'zingizning `id` ingiz bo'lsa — profilni ham. `avatar: null` — rasm olib tashlangan |
| `chat_typing` | `room, user_id, name, kind` | Ochilmagan xonada "yozmoqda"; juda katta guruhlarda yuborilmaydi |
| `presence` | `user_id, is_online, last_seen_at` | 1:1 suhbatdoshingiz onlayn yoki oflayn bo'ldi ([onlayn-holat.md](onlayn-holat.md)) |
| `support_ticket` | `reason, ticket` | O'z murojaatingiz o'zgardi ([murojaatlar real vaqtda](../api/support/real-vaqt.md)) |
| `supportTicket` | `reason, ticket` | Faqat support xodimlariga (admin panel): istalgan murojaat o'zgardi, `ticket` camelCase ([panel](../api/admin-panel/support.md)) |
| `session_revoked` | `session_id` | Biror seans yopildi. `session_id` o'z tokeningizdagi `sid` ga teng bo'lsa — tokenlarni o'chirib kirish sahifasiga o'ting; aks holda faol seanslar ro'yxatini yangilang. Yopilgan seansning ulanishlari keyin `4401` bilan yopiladi |

## Bog'liq hujjatlar

- [Bildirishnomalar REST hujjatlari](../api/notifications/README.md)
- [WebSocket indeksi](README.md)
