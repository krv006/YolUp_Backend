# 2026-12-19: guruh rasmi va nomi real vaqtda yangilanadi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yangi `chat_room_updated` hodisasi

**Endpointlar:** `ws/notifications/` va `ws/chat/<room_id>/`. Hodisani rasm qo'yish yoki olib tashlash
(`/chat/rooms/<id>/image/`, `/chat/channels/<id>/image/`), `PATCH /courses/<id>/` (`title`, `description`, `avatar`), kanal va
klubni tahrirlash yuboradi.

**Nima o'zgardi:** avval rasm almashganda boshqa ekran va qurilmalarga xabar kelmas, eski rasm sahifa yangilanguncha qolar edi.

**So'rov/javob farqi:**

`ws/notifications/` (hamma a'zoga, o'zgartirgan o'qituvchining o'ziga ham):

```json
{ "type": "chat_room_updated", "room": "<xona id>", "kind": "course", "course_id": "<kurs id>",
  "title": "B1", "description": "", "image": "https://<API_DOMENI>/media/..." }
```

Shu xona ochiq bo'lsa `ws/chat/<room_id>/` da `room_updated` keladi: yuqoridagi maydonlar va `announcement_only`, `announcement_mode` (eskirgan, doim `false`).

**Frontend nima qiladi:**

1. `chat_room_updated` kelganda chatlar ro'yxatida `room` bo'yicha, guruhlar ro'yxatida `course_id` bo'yicha `title` va rasmni
   almashtiring (guruh obyektida rasm maydoni `avatar`). `image: null` bo'lsa standart belgini ko'rsating.
2. Ochiq chat va guruh ma'lumotlari sahifasida `room_updated` dan faqat kelgan maydonlarni almashtiring.
3. Rasmni yuklagan ekranda `POST .../image/` javobidagi `image` ni darhol qo'ying, hodisani kutmang. Guruhlar, darslar va chatlar
   keshini ham shu qiymat bilan yangilang.

## 2. `DELETE /chat/rooms/<id>/image/` javobi tuzatildi

Avval kurs guruhida rasm o'chirilganda javobda eski rasm havolasi qaytar edi, endi `image: null`.

## Tegishli hujjatlar

- [Bildirishnoma WebSocket](../websocket/bildirishnomalar.md)
- [Chat WebSocket](../websocket/chat.md)
- [Xona sozlamalari](../api/chat/xona-sozlamalari.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
