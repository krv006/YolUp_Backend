# 2026-12-05: murojaatlar real vaqtda (ilova <-> admin panel)

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `support_ticket` va `supportTicket` hodisalari

**Endpointlar:** `ws/notifications/`.

**Nima o'zgardi:** admin paneldan javob yozilsa, foydalanuvchining "Mening murojaatlarim" sahifasi faqat yangilangandan keyin ko'rsatardi (holat ham "Ochiq" bo'lib qolardi). Foydalanuvchi yozsa, admin panel ham ko'rmasdi. Endi har bir o'zgarish (yangi murojaat, xabar, yopilish, baho) darhol keladi:

- murojaat egasiga `{"type": "support_ticket", "reason", "ticket"}` (`ticket` — `GET /api/v1/support/tickets/<id>/` shakli);
- support xodimlariga `{"type": "supportTicket", "reason", "ticket"}` (`ticket` — admin panel ro'yxati elementi, camelCase).

`reason`: `created`, `message`, `closed`, `rated`.

**So'rov/javob farqi:** yangi WS hodisalari. REST o'zgarmadi.

**Frontend nima qiladi:**

- Ilova: `support_ticket` bilan ro'yxat va ochiq suhbatni yangilang, holat belgisini `ticket.status` dan oling.
- Admin panel (stats-yolup): `ws/notifications/?token=<access>` ga ulaning, `supportTicket` bilan ro'yxat, filtr sanoqlari va ochiq suhbatni yangilang. Qayta ulanishda ro'yxatni REST'dan bir marta oling.

Batafsil: [Murojaatlar real vaqtda](../api/support/real-vaqt.md).

## Tegishli hujjatlar

- [Murojaatlar real vaqtda](../api/support/real-vaqt.md)
- [Panel: support murojaatlari](../api/admin-panel/support.md)
- [Bildirishnoma WebSocket](../websocket/bildirishnomalar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
