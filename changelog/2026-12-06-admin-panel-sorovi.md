# 2026-12-06: admin panel so'rovi — e'lon xatolari, demo o'qituvchi kirish ma'lumotlari, WebSocket

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. E'lonni bir nechta foydalanuvchiga yuborish: xatolar aniqlashtirildi

**Endpointlar:** `POST /api/admin/v1/announcements`, `GET /api/admin/v1/announcements/recipients`.

**Nima o'zgardi:**

- `{kind: "users", userIds}` da topilmagan, faol bo'lmagan yoki noto'g'ri id bo'lsa, javob endi `400` (avval `404` edi).
  `error.details.userIds` da aynan shu id'lar ro'yxati keladi.
- Takrorlangan id'lar bir marta hisoblanadi.
- `userIds` chegarasi — 1 dan 500 tagacha.
- `recipients` qidiruvida `role=parent` ham qabul qilinadi, lekin bo'sh ro'yxat qaytaradi: e'lon auditoriyasi o'quvchilar
  va tasdiqlangan o'qituvchilar.

**So'rov/javob farqi:** yuqoridagi xato formati. Muvaffaqiyatli javob o'zgarmadi.

**Frontend nima qiladi:** `400` da `details.userIds` dagi foydalanuvchilarni tanlovdan belgilab ko'rsatadi.

Batafsil: [E'lonlar](../api/admin-panel/elonlar.md).

## 2. Demo o'qituvchi: SMS ketmasa kirish ma'lumotlari javobda

**Endpointlar:** `POST /api/admin/v1/demo-teachers`.

**Nima o'zgardi:** `smsSent` `true` bo'lmasa (`false` yoki `null`), javobga
`credentials: {username, password}` qo'shiladi. Aks holda parol hech kimda qolmas edi. `smsSent: true` bo'lsa,
`credentials: null`. Parol faqat shu javobda va bir marta keladi: u saqlanmaydi va log'ga yozilmaydi. Javob
`Cache-Control: no-store` bilan qaytadi.

**So'rov/javob farqi:** javobda yangi `credentials` maydoni.

**Frontend nima qiladi:** `credentials` kelsa, oynani yopmasdan login va parolni nusxalash tugmasi bilan ko'rsatadi
(front tayyor).

Batafsil: [Demo o'qituvchi](../api/admin-panel/demo-oqituvchi.md).

## 3. Admin panel uchun WebSocket

**Endpointlar:** `ws/notifications/`.

**Nima o'zgardi:** backend o'zgarishi yo'q. Panel savollariga javob hujjatlashtirildi:

- admin access tokeni bilan ulanish ishlaydi;
- ochiq ulanish token muddati tugaganda yopilmaydi. `4401` seans yopilganda yoki eskirgan token bilan qayta ulanishda
  keladi;
- badge'lar uchun alohida hodisa yo'q: `supportTicket` kelganda `GET /badges` qayta so'raladi.

Batafsil: [Panel: real vaqt](../api/admin-panel/real-vaqt.md).

## Tegishli hujjatlar

- [E'lonlar](../api/admin-panel/elonlar.md)
- [Demo o'qituvchi](../api/admin-panel/demo-oqituvchi.md)
- [Panel: real vaqt](../api/admin-panel/real-vaqt.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
