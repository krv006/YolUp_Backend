# Bildirishnoma WebSocket

Manzil: `wss://<API_DOMENI>/ws/notifications/?token=<access>`. Yo'nalish: faqat serverdan mijozga. Ulanish qoidalari: [ulanish.md](ulanish.md).

## Serverdan mijozga

| `type` | Maydonlar | Izoh |
|---|---|---|
| `notification` | `notification` | Yangi bildirishnoma ([bildirishnomalar ro'yxati](../api/notifications/inbox.md) dagi sxema) |
| `chat_activity` | `room, message_id, sender_id, created_at` | Chatlar ro'yxatini yangilash uchun |
| `chat_typing` | `room, user_id, name, kind` | Ochilmagan xonada "yozmoqda"; juda katta guruhlarda yuborilmaydi |
| `presence` | `user_id, is_online, last_seen_at` | 1:1 suhbatdoshingiz onlayn yoki oflayn bo'ldi |
| `session_revoked` | `session_id` | Biror seans yopildi. `session_id` o'z tokeningizdagi `sid` ga teng bo'lsa — tokenlarni o'chirib kirish sahifasiga o'ting; aks holda faol seanslar ro'yxatini yangilang. Yopilgan seansning ulanishlari keyin `4401` bilan yopiladi |

## Bog'liq hujjatlar

- [Bildirishnomalar REST hujjatlari](../api/notifications/README.md)
- [WebSocket indeksi](README.md)
