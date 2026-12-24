# 2026-12-05: shaxsiy chat so'rovi real vaqtda

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `chat_room` hodisasi

**Endpointlar:** WebSocket `ws/notifications/`, hodisa `chat_room`. Uni yuboradigan amallar: `POST /api/v1/chat/rooms/direct/request/`, `POST /api/v1/chat/rooms/direct/open/`, `POST /api/v1/chat/rooms/direct/respond/`.

**Nima o'zgardi:** avval o'quvchi o'qituvchiga birinchi marta yozish so'rovini yuborsa, o'qituvchi uni faqat sahifani yangilagach ko'rardi; qabul qilinganini o'quvchi ham yangilagach bilardi. Endi har ikki tomonga darhol hodisa keladi.

**So'rov/javob farqi:** REST javoblari o'zgarmadi. Yangi WebSocket hodisasi:

```json
{"type": "chat_room", "reason": "direct_request", "room": {"id": "...", "kind": "direct", "direct_status": "pending", "other_user": {...}}}
```

`reason`: `direct_request`, `direct_open`, `direct_accept`, `direct_block`. `room` — `GET /api/v1/chat/rooms/<id>/` bilan bir xil obyekt, qabul qiluvchining o'z ko'rinishida (`other_user` — suhbatdosh).

**Frontend nima qiladi:** `ws/notifications/` da `chat_room` ni tinglang: xona ro'yxatda bo'lsa `room.id` bo'yicha almashtiring, bo'lmasa ro'yxat tepasiga qo'shing. Ochiq turgan chat shu xona bo'lsa, `direct_status` va `capabilities` ni yangilang (qabul qilinsa yozish maydoni ochiladi). Noma'lum xona uchun kelgan `chat_activity` da ham xonani `GET /api/v1/chat/rooms/<id>/` bilan olib ro'yxatga qo'shing.

## Tegishli hujjatlar

- [Shaxsiy chat](../api/chat/shaxsiy-chat.md)
- [Bildirishnomalar WebSocket](../websocket/bildirishnomalar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
