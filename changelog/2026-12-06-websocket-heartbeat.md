# 2026-12-06: WebSocket uzilishlari — heartbeat va bardoshlilik

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `ping` / `pong` va noto'g'ri xabarga bardoshlilik

**Endpointlar:** `ws/notifications/`, `ws/chat/<room_id>/`, `ws/board/<lesson_id>/`.

**Nima o'zgardi:**

- Hamma ulanishlarda heartbeat bor: `{"type": "ping", "ts"}` yuborilsa, `{"type": "pong", "ts"}` qaytadi.
- JSON bo'lmagan yoki noma'lum xabar endi ulanishni uzmaydi. Ilgari ulanish `1011` bilan yopilardi.
- Server tomonida uzoq ochiq turgan ulanishlar va hodisa ko'p bo'lgan paytlar uchun barqarorlik oshirildi. Hodisalar
  jimgina yo'qolmaydi.

**So'rov/javob farqi:** yangi `ping` va `pong` xabarlari. Qolgan hodisalar o'zgarmadi.

**Frontend nima qiladi:**

- Har 25 soniyada `ping` yuboradi. `pong` 10 soniyada kelmasa, qayta ulanadi.
- Kutish oralig'i oshib boradigan qayta ulanishni qiladi (1 s dan 30 s gacha, tasodifiy qo'shimcha bilan).
- `4401` da tokenni yangilab qayta ulanadi.
- Ulanishni bitta joyda saqlaydi va `CONNECTING` holatidagi soketni yopmaydi. Brauzerdagi «closed before the connection
  is established» xabari shundan chiqadi.

Batafsil: [WebSocket ulanishi](../umumiy/websocket.md).

## Tegishli hujjatlar

- [WebSocket ulanishi](../umumiy/websocket.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
