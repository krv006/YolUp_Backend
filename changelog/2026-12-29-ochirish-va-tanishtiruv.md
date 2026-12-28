# 2026-12-29: guruh, klub va kanalni o'chirish, tanishtiruv oynasi

**Holat: main.**

## 1. Butunlay o'chirish huquqi: `capabilities.delete_room`

**Endpointlar:** `GET /api/v1/chat/rooms/`, `GET /api/v1/chat/rooms/<id>/`; o'chirish: `DELETE /api/v1/courses/<id>/`, `/api/v1/clubs/<id>/`, `/api/v1/chat/channels/<id>/`

**Nima o'zgardi:** xonada kim guruh, klub yoki kanalni butunlay o'chira olishi alohida maydonda keladi. Guruh yoki klub o'chirilsa materiallari ham butunlay o'chadi, kanal o'chirilsa fayllari ham o'chadi (boshqa chatga uzatilgan fayl qoladi).

**So'rov/javob farqi:** xona `capabilities` ida yangi `delete_room` (bool): faqat egasida `true`, shaxsiy chatda doim `false`. O'chirilgan guruh materialining fayli `404` qaytaradi. `DELETE /chat/rooms/<id>/leave/` o'zgarmadi: u faqat ro'yxatdan yashiradi.

**Frontend nima qiladi:** egasiga "Suhbatni o'chirish" o'rniga turiga mos `DELETE` ni chaqiradigan tugma chiqaring va oldin tasdiq so'rang. `leave/` tugmasini "Ro'yxatdan yashirish" deb nomlang.

## 2. Tanishtiruv oynasi bir marta: `app_tour_seen`

**Endpointlar:** `GET, PATCH /api/v1/auth/me/`

**Nima o'zgardi:** ilova bilan tanishtiruv oynasi ko'rilgani akkauntda saqlanadi.

**So'rov/javob farqi:** `me` da yangi `app_tour_seen` (bool, standart `false`). `PATCH {"app_tour_seen": true}` bilan yoziladi; bool bo'lmasa `400`.

**Frontend nima qiladi:** oynani faqat `false` bo'lsa ko'rsating, tugatilsa yoki o'tkazib yuborilsa `true` yuboring.

## Tegishli hujjatlar

- [Mobil ilova vazifalari (2026-12-29)](../vazifalar/2026-12-29-mobil.md)
- [Chat xonalari](../api/chat/xonalar.md)
- [Guruhlar](../api/lessons/guruhlar.md)
- [Profil](../api/auth/profil.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
