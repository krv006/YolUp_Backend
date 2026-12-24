# 2026-12-24: "Umumiy" papka o'quvchi va ota-onaga ochildi

**Holat: deploy qilingan (2026-12-24).**

## Nima o'zgardi

- Darsga bog'lanmay yuklangan material o'quvchi va ota-onaga ko'rinadi. **Avval yuklangan fayllar ham ochildi.** (2026-12-04 dagi "faqat o'qituvchi" qoidasi bekor qilindi.)
- O'quvchi guruh chatiga yuborilgan fayllarni ham "Umumiy" papkada ko'radi. Ota-onaga chat fayllari yopiq.

## Endpointlar

`GET /api/v1/materials/`, `materials/<id>/file/`, `materials/courses/`, `materials/courses/<id>/lessons/`.

## So'rov va javob farqi

- `general.available` endi doim `true`; `general.file_count` o'quvchi va ota-onada ham haqiqiy son.
- `materials/courses/` dagi `file_count` darssiz fayllarni ham sanaydi.
- Darssiz faylni yuklab olish o'quvchi va ota-onaga `403` o'rniga `200`.

## Frontend nima qiladi

- "Umumiy" papka tugmasini `general.available` bo'yicha ko'rsatishda davom eting.
- O'qituvchiga yuklash oynasida "Umumiy" papkadagi fayl o'quvchi va ota-onaga ko'rinishini yozing.
