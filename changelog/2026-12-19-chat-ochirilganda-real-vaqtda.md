# 2026-12-19: kurs o'chirilganda chat real vaqtda yo'qoladi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yangi `chat_room_deleted` hodisasi

**Endpointlar:** `ws/notifications/` va `ws/chat/<room_id>/`. Hodisani `DELETE /api/v1/courses/<id>/`,
`DELETE /api/v1/chat/channels/<id>/` va klubni o'chirish yuboradi.

**Nima o'zgardi:** avval kurs o'chirilganda chat ro'yxatda sahifa yangilanguncha turib qolar, bosilganda `404` chiqar edi.
Endi hamma a'zoga, jumladan o'chirgan o'qituvchining hamma qurilmasiga hodisa keladi. O'chirilgan klub chati ham endi
xonalar ro'yxatida qaytmaydi.

**So'rov/javob farqi:**

`ws/notifications/`:

```json
{ "type": "chat_room_deleted", "room": "<xona id>", "kind": "course", "course_id": "<kurs id>" }
```

Shu xona ochiq bo'lsa `ws/chat/<room_id>/` da, so'ng ulanish `4403` bilan yopiladi:

```json
{ "type": "removed", "reason": "room_deleted", "room": "<xona id>" }
```

**Frontend nima qiladi:**

1. `chat_room_deleted` kelganda `room` ni chatlar ro'yxatidan, `course_id` ni guruhlar ro'yxatidan olib tashlang va o'qilmaganlar
   sonini yangilang. Xona ro'yxatda bo'lmasa, hodisani e'tiborsiz qoldiring.
2. Shu xona ochiq bo'lsa uni yoping va chatlar ro'yxatiga qayting. O'chirilgan xonaga boshqa so'rov yubormang, qayta ulanmang.
3. Kursni o'chirgan sahifada ham `204` dan keyin shu kursga tegishli so'rovlarni to'xtating.

## Tegishli hujjatlar

- [Bildirishnoma WebSocket](../websocket/bildirishnomalar.md)
- [Chat WebSocket](../websocket/chat.md)
- [Guruhlar](../api/lessons/guruhlar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
