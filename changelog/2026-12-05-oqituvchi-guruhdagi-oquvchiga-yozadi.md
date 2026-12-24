# 2026-12-05: o'qituvchi guruhiga qo'shilgan har qanday o'quvchiga yozadi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Tasdiq kutayotgan o'quvchiga ham yozish mumkin

**Endpointlar:** `POST /api/v1/chat/rooms/direct/open/`, odamlar qidiruvi va kontaktlardagi `can_message`.

**Nima o'zgardi:** taklif havolasi tasdiq talab qilsa, havola orqali kirgan o'quvchi "kutilmoqda" holatida qolardi va o'qituvchi unga chat ocha olmasdi (`403`). Endi guruhga qo'shilgan har qanday o'quvchi (tasdiq kutayotgani ham) uchun `can_message: "write"` va `direct/open` ishlaydi. Guruhdan rad etilgan o'quvchi kirmaydi.

**So'rov/javob farqi:** yo'q (avval `403` qaytgan holatlarda endi `200`).

**Frontend nima qiladi:** hech narsa. `can_message` bo'yicha "Yozish" tugmasini ko'rsatish yetarli.

## 2. O'qituvchi yozsa kutayotgan chat ochiladi

**Endpointlar:** xabar yuborish (REST va `ws/chat/<room_id>/`).

**Nima o'zgardi:** o'quvchi avval so'rov yuborgan bo'lsa, chat `pending` edi va o'qituvchining xabari "Chat hali ochiq emas" deb rad etilardi. Endi o'qituvchi `pending` yoki o'zi bloklagan chatga yozsa, chat `active` bo'ladi va xabar ketadi. Ikkala tomonga `chat_room` hodisasi `reason: "direct_accept"` bilan keladi. Spam chat yopiq qoladi.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** o'qituvchi tomonda `pending` chatda ham yozish maydonini ko'rsating (xonadagi `capabilities` ga qarang). `direct_accept` hodisasida xonaning `direct_status` ini yangilang.

Batafsil: [Shaxsiy chat](../api/chat/shaxsiy-chat.md).

## Tegishli hujjatlar

- [Shaxsiy chat](../api/chat/shaxsiy-chat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
