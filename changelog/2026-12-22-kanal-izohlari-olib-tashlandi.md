# 2026-12-22: kanalda izoh yozish olib tashlandi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Kanal izohlari

**Endpointlar:** `POST /api/v1/chat/rooms/<id>/send/`, `/messages/`, `GET /api/v1/chat/rooms/<id>/messages/?thread=`, `ws/chat/`

**Nima o'zgardi:** kanal postiga izoh yozib bo'lmaydi, eski izohlar ko'rinmaydi. A'zolar kanalda "yozmoqda" bo'lib ham ko'rinmaydi.

**So'rov/javob farqi:** `thread_root_id` yuborilsa `400` (`details.thread_root_id`); `can_comment` va `capabilities.comment` doim `false`; `comment_count` doim `0`; `?thread=` bo'sh; WebSocket'da `channel_comment` hodisasi kelmaydi. **Buzuvchi o'zgarish.**

**Frontend nima qiladi:** kanal ekranidan izoh tugmasi, izohlar soni va izohlar oynasini olib tashlang.

## 2. Kanal tavsifi

**Endpointlar:** `POST /api/v1/chat/channels/`, `PATCH /api/v1/chat/channels/<id>/`

**Nima o'zgardi:** `description` 2000 belgidan uzun bo'lsa saqlanmaydi.

**So'rov/javob farqi:** ilgari matn qirqilib saqlanardi, endi `400`.

**Frontend nima qiladi:** maydonga `maxLength: 2000` qo'ying.

## Tegishli hujjatlar

- [Kanallar](../api/chat/kanallar.md)
- [Xabar yuborish](../api/chat/xabar-yuborish.md)
- [Chat WebSocket](../websocket/chat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
