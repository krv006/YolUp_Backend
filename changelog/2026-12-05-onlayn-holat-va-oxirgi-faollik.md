# 2026-12-05: onlayn holat va oxirgi faollik

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Tab yashirilganda yoki ilova fonga o'tganda oflayn

**Endpointlar:** WebSocket `ws/notifications/` va `ws/chat/<room_id>/`: yangi mijoz xabari `presence`; server hodisasi `presence` (o'zgarmadi).

**Nima o'zgardi:**

- Avval foydalanuvchi faqat chat xonasi ochiq turganda onlayn sanalardi va boshqa tabga o'tsa ham onlayn qolardi. "Oxirgi faollik" faqat ulanish yopilganda yangilanardi.
- Endi umumiy `ws/notifications/` ulanishi ham sanaladi: ilova ochiq bo'lsa, onlayn.
- Mijoz `{"type": "presence", "state": "away"}` yuborsa, shu ulanish hisobdan chiqadi. Hamma ulanishlar `away` yoki yopiq bo'lsa, foydalanuvchi oflayn bo'ladi, `last_seen_at` shu paytga yoziladi va suhbatdoshlarga `presence` (`is_online: false`) boradi.
- `active` yuborilsa, yana onlayn bo'ladi.

**So'rov/javob farqi:** yangi mijoz xabari:

```json
{ "type": "presence", "state": "away" }
{ "type": "presence", "state": "active" }
```

Serverdan keladigan `presence` hodisasining shakli o'zgarmadi.

**Frontend nima qiladi:**

- **Web:** `visibilitychange` da ochiq ulanishlarning har biriga `away` yoki `active` yuboring. Qayta ulanishda sahifa yashirin bo'lsa, darhol `away` yuboring.
- **Mobil:** ilova fonga o'tganda `away` yuboring (yoki ulanishlarni yoping), qaytganda `active` yuboring (yoki qayta ulaning).
- Suhbat sarlavhasida `presence` hodisasi bo'yicha "onlayn" yoki "oxirgi marta ... da" ni yangilang.

## Tegishli hujjatlar

- [Onlayn holat va oxirgi faollik](../websocket/onlayn-holat.md)
- [Bildirishnoma WebSocket](../websocket/bildirishnomalar.md)
- [Chat WebSocket](../websocket/chat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
