# 2026-12-06: jonli dars ichida guruh chati

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Token javobida `chat_room_id`

**Endpointlar:** `POST /api/v1/live/token/`.

**Nima o'zgardi:** meeting ichida guruh chatini ochish uchun token javobiga kursning guruh chati id si (`chat_room_id`)
qo'shildi. Endi o'qituvchi chatga o'tish uchun darsdan chiqmaydi.

**So'rov/javob farqi:** javobda yangi `chat_room_id` maydoni (uuid yoki `null`). Qolgan maydonlar o'zgarmadi.

**Frontend nima qiladi:**

- Meeting'ga "Chat" tugmasi va yon panel qo'shiladi.
- Panelda mavjud chat komponenti shu `chat_room_id` bilan ishlatiladi: xabarlar, fayl va rasm yuborish, ochish, reaksiya
  va boshqalar.
- Fayl yoki rasm meeting ustidagi modalda ochiladi.

Batafsil: [Dars ichida guruh chati](../api/live/dars-ichida-chat.md).

## Tegishli hujjatlar

- [Dars ichida guruh chati](../api/live/dars-ichida-chat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
