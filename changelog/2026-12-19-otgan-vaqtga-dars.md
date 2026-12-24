# 2026-12-19: darsni o'tgan vaqtga ko'chirib bo'lmaydi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `starts_at` tahrirlashda ham tekshiriladi

**Endpointlar:** `PUT, PATCH /api/v1/lessons/<id>/` (`?scope=one|series`).

**Nima o'zgardi:** yangi darsni o'tgan vaqtga qo'shish avvaldan taqiqlangan edi, lekin mavjud darsni o'tgan sanaga
ko'chirish mumkin edi. Endi bu ham `400` qaytaradi.

**So'rov/javob farqi:**

```json
{ "success": false, "error": { "details": { "starts_at": ["Dars boshlanish vaqti o'tgan bo'lishi mumkin emas."] } } }
```

`scope=series` da seriyaning boshqa darsi o'tgan vaqtga tushib qolsa ham `details.starts_at` keladi va hech qaysi dars o'zgarmaydi.
`starts_at` o'zgarmagan bo'lsa, o'tgan darsning boshqa maydonlari avvalgidek tahrirlanadi.

**Frontend nima qiladi:**

1. Dars qo'shish va tahrirlash oynasida o'tgan kunlarni, bugun uchun o'tib ketgan soatlarni tanlab bo'lmaydigan qiling
   (Toshkent vaqti bo'yicha).
2. Kalendarda darsni o'tgan kunga surishga ruxsat bermang; `400` kelsa darsni eski joyiga qaytaring.
3. `details.starts_at` matnini vaqt maydoni ostida ko'rsating.

## Tegishli hujjatlar

- [Darslar](../api/lessons/darslar.md)
- [Darslarni ommaviy rejalashtirish](../api/lessons/dars-rejalashtirish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
