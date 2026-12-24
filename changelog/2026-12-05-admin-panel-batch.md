# 2026-12-05: admin panel uchun batch (`POST /api/admin/v1/batch`)

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Panel so'rovlarini bitta so'rovga yig'ish

**Endpointlar:** yangi `POST /api/admin/v1/batch`; `POST /api/v1/batch/` endi `/api/admin/v1/...` yo'llarini ham qabul qiladi.

**Nima o'zgardi:** panel ochilganda ketadigan `me`, `teachers/roster`, `support/tickets`, `complaints`, `notifications`, `plans/overview` so'rovlarini bitta so'rovda olish mumkin. Har ichki so'rov o'z ruxsati bilan ishlaydi, `body` — endpointning odatiy camelCase javobi.

**So'rov/javob farqi:** yangi endpoint; mavjud endpointlar o'zgarmadi.

**Frontend nima qiladi (stats-yolup):** panel yuklanishidagi parallel GET'larni bitta `POST /api/admin/v1/batch` ga yig'ing, natijalarni React Query keshiga `setQueryData` bilan yozing. Har element `status` ini alohida tekshiring. `?_rsc=` so'rovlari Next.js prefetch'i, xato emas (kamaytirish: `<Link prefetch={false}>`).

Batafsil: [Panel batch](../api/admin-panel/batch.md).

## Tegishli hujjatlar

- [Panel batch](../api/admin-panel/batch.md)
- [Asosiy API batch](../api/tizim/batch.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
