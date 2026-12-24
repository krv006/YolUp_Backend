# 2026-12-05: chat sarlavhasidagi "onlayn" / "oxirgi faollik" sahifani yangilamasdan o'zgaradi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `presence` hodisasi xona ulanishiga ham keladi

**Endpointlar:** `ws/chat/<room_id>/` (1:1 xona), `ws/notifications/`.

**Nima o'zgardi:** suhbatdosh onlayn bo'lsa yoki chiqib ketsa, `presence` hodisasi avval faqat `ws/notifications/` ga kelardi. Endi o'sha 1:1 xonaning `ws/chat/<room_id>/` ulanishiga ham keladi. Chat sahifasi faqat xona ulanishini tinglasa ham sarlavha yangilanadi.

**So'rov/javob farqi:** `ws/chat/<room_id>/` da yangi hodisa turi (format `ws/notifications/` dagi bilan bir xil):

```json
{ "type": "presence", "user_id": "...", "is_online": false, "last_seen_at": "2026-12-05T14:03:11+05:00" }
```

**Frontend nima qiladi:** chat sarlavhasi (`Hozirgina faol edi`, `Hozir onlayn`) REST qiymatini faqat boshlang'ich holat sifatida olsin. `presence` hodisasi kelganda, `user_id` sarlavhadagi odam bo'lsa, `is_online` va `last_seen_at` ni darhol yangilasin. Hozir sarlavha faqat sahifa yangilanganda o'zgaryapti. Nisbiy vaqt ("5 daqiqa oldin") taymer bilan qayta hisoblansin.

Batafsil: [Onlayn holat](../websocket/onlayn-holat.md).

## Tegishli hujjatlar

- [Onlayn holat](../websocket/onlayn-holat.md)
- [Chat WebSocket](../websocket/chat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
