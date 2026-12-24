# 2026-12-19: guruhdagi e'lon rejimi olib tashlandi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).** **Buzuvchi o'zgarish.**

## 1. Guruhda doim hamma a'zo yozadi

**Endpoint:** `PATCH /api/v1/chat/rooms/<id>/`

**Nima o'zgardi:** "E'lon rejimi" (faqat o'qituvchi yozadi) endi yo'q. Rejim yoqilgan guruhlar yangilanish bilan avtomatik ochiladi.
Kanallar o'zgarmadi: postni faqat egasi yozadi, a'zolar izoh qoldiradi.

**So'rov/javob farqi:**

| So'rov | Avval | Endi |
|---|---|---|
| `{"announcement_mode": true}` | `200`, rejim yoqilar edi | `400` |
| `{"announcement_mode": false}` | `200` | `200`, o'zgarish yo'q |

Xona javobidagi `announcement_only`, `announcement_mode` va `capabilities.announcement` hozircha qoladi, lekin doim `false`.

**Frontend nima qiladi:**

1. "Guruh ma'lumotlari" sahifasidan "E'lon rejimi" qatori va tugmasini olib tashlang.
2. Chatdagi "faqat o'qituvchi yozadi" holatini olib tashlang. Yozish maydonini `can_write` ga qarab ko'rsating.
3. `announcement_mode_on` va `announcement_mode_off` tizim xabarlari yangi yaratilmaydi, eski chatlar tarixida qolishi mumkin.

## Tegishli hujjatlar

- [Xona sozlamalari](../api/chat/xona-sozlamalari.md)
- [Xonalar](../api/chat/xonalar.md)
- [Chat WebSocket](../websocket/chat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
