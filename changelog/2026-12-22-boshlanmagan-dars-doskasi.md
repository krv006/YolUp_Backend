# 2026-12-22: boshlanmagan darsning doskasi o'quvchiga yopiq

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Doskani ochish

**Endpointlar:** `/api/v1/board/<lesson_id>/...`, `ws/board/<lesson_id>/`

**Nima o'zgardi:** o'quvchi doskani faqat jonli yoki tugagan darsda ochadi. O'qituvchi oldindan ham ochadi.

**So'rov/javob farqi:** boshlanmagan darsda `403` "Dars hali boshlanmagan.", bekor qilinganda `403` "Dars bekor qilingan."; WebSocket yangi `4409` kodi bilan yopiladi. **Buzuvchi o'zgarish.**

**Frontend nima qiladi:** `status` `live` yoki `finished` bo'lmasa o'quvchiga doska tugmasini ko'rsatmang. `4409` da avtomatik qayta ulanmang, dars jonli bo'lganda ulaning.

## 2. Chizish ruxsati

**Endpointlar:** `POST /api/v1/board/<lesson_id>/grant/`

**Nima o'zgardi:** oldindan berilgan ruxsat dars jonli bo'lgandan keyin ishlaydi.

**So'rov/javob farqi:** `student_ids` ro'yxat bo'lmasa `400`; element `size` son bo'lmasa `400`.

**Frontend nima qiladi:** o'zgarish shart emas.

## Tegishli hujjatlar

- [Doska holati va chizish](../api/board/holat-va-chizish.md)
- [Chizish ruxsati](../api/board/chizish-ruxsati.md)
- [Doska WebSocket](../websocket/doska.md)
- [WebSocket ulanishi](../umumiy/websocket.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
