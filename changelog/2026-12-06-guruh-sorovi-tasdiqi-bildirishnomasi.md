# 2026-12-06: guruhga qo'shilish so'rovi tasdiqlansa yoki rad etilsa o'quvchiga xabar

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `enrollment.approved` va `enrollment.declined` bildirishnomalari

**Endpointlar:** `POST /api/v1/courses/requests/respond/` (o'qituvchi), bildirishnomalar va `ws/notifications/`.

**Nima o'zgardi:** o'qituvchi so'rovni tasdiqlasa yoki rad etsa, o'quvchiga hech qanday hodisa bormasdi va guruh unda sahifa yangilanmaguncha ko'rinmasdi. Endi o'quvchiga bildirishnoma (push bilan) keladi:

- tasdiqlandi: `kind: "enrollment.approved"`, `«<guruh>» guruhiga qo'shilish so'rovingiz tasdiqlandi.`;
- rad etildi: `kind: "enrollment.declined"`, `«<guruh>» guruhiga qo'shilish so'rovingiz rad etildi.`

`sender` — o'qituvchi, `link_type: "course"`, `link_id` — kurs id. Faqat holat o'zgarganda yuboriladi.

**So'rov/javob farqi:** yangi bildirishnoma turlari. Endpoint javobi o'zgarmadi.

**Frontend nima qiladi:** hech narsa (tayyor): `link_type: "course"` kelganda kurslar keshi va chat ro'yxati qayta so'raladi. Ixtiyoriy: bildirishnoma sozlamalarida bu turlarni o'chirish imkoniyati (`muted_kinds`).

Batafsil: [Guruhga qo'shilish](../api/lessons/guruhga-qoshilish.md).

## Tegishli hujjatlar

- [Guruhga qo'shilish va taklif havolasi](../api/lessons/guruhga-qoshilish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
