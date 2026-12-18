# 2026-12-18: E2E audit tuzatishlari: baholash, qayta qo'shilish, parallel so'rovlar, bildirishnomalar

**Holat: main** (PR #11; productionga chiqqani alohida tasdiqlanmagan).

## 1. Darsni faqat qatnashgan o'quvchi baholaydi (xatti-harakat o'zgardi)

`POST /api/v1/lessons/<id>/rate/`: darsga kirmagan o'quvchi endi `403` oladi ("Faqat darsda qatnashgan o'quvchi darsni baholay oladi."). Dars kartasidagi `attended` maydoni bo'yicha baholash tugmasini faqat qatnashganlarga ko'rsating. **Buzuvchi o'zgarish:** avval guruhdagi har kim baholay olardi.

## 2. Guruhdan chiqib qayta qo'shilgan o'quvchining tarixi saqlanadi

Chiqarilganda yozuv o'chirilsa ham asl birinchi qo'shilgan sana saqlanadi va qayta qo'shilganda tiklanadi: oldingi darslar davomatda qoladi, chiqib turgan davri darslari esa "kelmadi" bo'lmaydi. [Davomat](../api/lessons/davomat.md). Maydon nomlari o'zgarmadi.

## 3. Parallel so'rovlar

Ikki marta bosish: guruhga yozilish `500` bermaydi, vazifa dublikat topshirilmaydi (`400`), dars bir marta bekor qilinadi va xabar bitta ketadi.

## 4. Boshqa

- `POST /lessons/` va ommaviy qo'shishda `duration_min` 1-720; aks holda `400`.
- `POST /auth/logout/` `refresh` berilmasa ham joriy seansni yopadi.
- Noma'lum `/api/...` yo'li JSON `404`; JSON tanada NUL belgisi `400`.
- Bildirishnomalar: `new_assignment`, `new_quiz` (avval `kind` bo'sh), ota-onaga `link.approved`, `enrollment.approved`, `lesson_cancelled`, `homework_reviewed`; o'quvchiga `enrollment.removed`: [ro'yxat](../api/notifications/inbox.md).

## Tegishli hujjatlar

- [Darsni baholash](../api/lessons/dars-baholash.md)
- [Davomat](../api/lessons/davomat.md)
- [Token va chiqish](../api/auth/tokenlar-va-chiqish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
