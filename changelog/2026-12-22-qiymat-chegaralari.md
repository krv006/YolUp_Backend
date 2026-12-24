# 2026-12-22: son, sana va matn chegaralari: qirqish o'rniga aniq `400`

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Sana va sonlar

**Endpointlar:** dars, jadval, imtihon, test, uy vazifasi, ovozli xona yaratish va tahrirlash; `PATCH /api/v1/auth/me/`

**Nima o'zgardi:** juda katta son yoki uzoq sana saqlanmaydi.

**So'rov/javob farqi:** `400`, `details.<maydon>` da ruxsat etilgan chegara yoziladi.

**Frontend nima qiladi:** maydonlarga chegarani oldindan qo'ying, `400` matnini maydon ostida ko'rsating.

## 2. Uzun matnlar

**Endpointlar:** uy vazifasini topshirish va baholash, davomat izohi, murojaat, admin javobi va e'loni

**Nima o'zgardi:** uzun matn endi jim qirqilmaydi.

**So'rov/javob farqi:** chegaradan uzun matn `400` qaytaradi (ilgari `200/201` va qirqilgan matn). **Buzuvchi o'zgarish.**

**Frontend nima qiladi:** `maxLength` va belgilar hisoblagichini qo'ying. `400` da foydalanuvchi yozgan matnni o'chirib yubormang.

## 3. Demo o'qituvchi telefoni

**Endpointlar:** `POST /api/admin/v1/demo-teachers`

**Nima o'zgardi:** `phone` son bo'lib kelsa ham qabul qilinadi.

**So'rov/javob farqi:** noto'g'ri turda `400`, `details.phone` (ilgari umumiy server xatosi).

**Frontend nima qiladi:** o'zgarish shart emas.

## Tegishli hujjatlar

- [Qiymat chegaralari](../umumiy/qiymat-chegaralari.md)
- [Xato formati](../umumiy/xato-formati.md)
- [Demo o'qituvchi](../api/admin-panel/demo-oqituvchi.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
