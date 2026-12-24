# 2026-12-22: ovozli xona: taklif qilish, bildirishnomalar, kirish holati

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Taklif qilish

**Endpointlar:** `GET /api/v1/voice-rooms/<id>/invitable/?q=`, `POST /api/v1/voice-rooms/<id>/invite/`

**Nima o'zgardi:** xona egasi va o'qituvchi guruh a'zolarini taklif qiladi, ular so'rovsiz kiradi.

**So'rov/javob farqi:** yangi endpointlar.

**Frontend nima qiladi:** xona ichiga "Taklif qilish" oynasini qo'shing: qidiruv, ro'yxat, `request_status` va `is_inside` belgilari.

## 2. Xona maydonlari

**Endpointlar:** `GET /api/v1/voice-rooms/`, `GET /api/v1/voice-rooms/<id>/`

**Nima o'zgardi:** xona kartasida kim ochgani va foydalanuvchi kira olishi ko'rinadi.

**So'rov/javob farqi:** `host_name`, `my_request_status`, `can_join` qo'shildi.

**Frontend nima qiladi:** tugmani `can_join` va `my_request_status` bo'yicha ko'rsating: "Kirish", "So'rov yuborish", "Kutilmoqda".

## 3. Kirish so'rovlari

**Endpointlar:** `GET /api/v1/voice-rooms/<id>/requests/`, `approve/`, `deny/`

**Nima o'zgardi:** so'rovda ism va rasm keladi. Xona ichidagi odamning so'rovi rad etilsa, u xonadan chiqariladi. Yopilgan xonadagi so'rovga javob berib bo'lmaydi.

**So'rov/javob farqi:** `name`, `avatar` qo'shildi; yopilgan xonada `400`.

**Frontend nima qiladi:** so'rovlar ro'yxatida `name` va `avatar` ni ko'rsating.

## 4. Bildirishnomalar

**Endpointlar:** `ws/notifications/`, push, `GET /api/v1/notifications/`

**Nima o'zgardi:** xona ochilishi, belgilanishi, taklif, so'rov va unga javob haqida xabar boradi.

**So'rov/javob farqi:** yangi turlar: `voice.opened`, `voice.scheduled`, `voice.invited`, `voice.join_requested`, `voice.request_approved`, `voice.request_denied`; `link_type: voice_room`, `link_id` xona id.

**Frontend nima qiladi:** bosilganda shu xonani oching.

## Tegishli hujjatlar

- [Taklif qilish](../api/voice-rooms/taklif-qilish.md)
- [Xonalar](../api/voice-rooms/xonalar.md)
- [Kirish so'rovlari](../api/voice-rooms/kirish-sorovlari.md)
- [Bildirishnoma turlari](../api/notifications/bildirishnoma-turlari.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
