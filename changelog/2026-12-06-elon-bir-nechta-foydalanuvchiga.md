# 2026-12-06: admin panel — e'lonni bir nechta foydalanuvchiga yoki rol bo'yicha yuborish

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yangi auditoriyalar: `users`, `teachers`, `students`

**Endpointlar:** `POST /api/admin/v1/announcements`, `GET /api/admin/v1/announcements`,
`GET /api/admin/v1/announcements/recipients`.

**Nima o'zgardi:** e'lonni oldin faqat bitta foydalanuvchiga yoki hammaga yuborish mumkin edi. Endi bir martada
quyidagilarga ham yuboriladi:

- tanlangan bir nechta foydalanuvchiga (masalan, bir nechta o'qituvchiga);
- barcha o'qituvchilarga;
- barcha o'quvchilarga.

**So'rov/javob farqi:**

- `audience` uchun yangi turlar:
  - `{kind: "users", userIds: [...]}` (500 tagacha);
  - `{kind: "teachers"}`;
  - `{kind: "students"}`.
- Ro'yxat va javobdagi e'lon `audience` maydoni shu turlarda qaytadi. `users` turida tanlanganlar ro'yxati ham keladi.
- `recipients` da yangi `role` parametri (`teacher` | `student`). Natijalar soni 6 tadan 20 tagacha oshdi.
- `all` va `user` turlari o'zgarmadi.

**Frontend nima qiladi:**

- Foydalanuvchi qidiruvini ko'p tanlovli (chip) qiladi va yuborishda `users` ni ishlatadi.
- "Barcha o'qituvchilar" va "Barcha o'quvchilar" variantlarini qo'shadi.
- Tarixda yangi `audience` turlarini ko'rsatadi.

Batafsil: [E'lonlar](../api/admin-panel/elonlar.md).

## Tegishli hujjatlar

- [E'lonlar](../api/admin-panel/elonlar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
