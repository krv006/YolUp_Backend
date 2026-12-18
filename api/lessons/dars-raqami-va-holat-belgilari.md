# Dars raqami va holat belgilari

Mavzusiz darslar (takrorlanuvchi jadvaldan yaratilgan) hammasi bir xil kurs nomi bilan chiqmasligi uchun dars tartib raqami, shuningdek jadvalda dars holatini to'g'ri ko'rsatish uchun belgilar.

## Maydonlar

| Maydon | Qayerda | Ma'nosi |
|---|---|---|
| `number` | `GET /lessons/`, `GET /lessons/<id>/`, `GET /schedule/` (`results[]` dagi dars), `GET /materials/courses/<id>/lessons/` va `.../lessons/<id>/` | Guruhdagi tartib raqami ("N-dars"): bekor qilinmagan darslar ichida shu darsgacha bo'lganlar soni. Bekor qilingan darsda va ro'yxatdan tashqarida `null` |
| `is_missed` | `GET /lessons/`, `GET /lessons/<id>/` | `true`: dars `scheduled`, lekin tugash vaqti (`starts_at + duration_min`) o'tib ketgan, hech kim boshlamagan. Jadvalda "O'tkazib yuborilgan" deb ko'rsating |
| `blocks_slot` | `GET /lessons/`, `GET /lessons/<id>/` | Dars shu vaqt oralig'ini band qiladimi: faqat `scheduled` va `live` da `true`. `finished` va `cancelled` darsni band deb hisoblamang |

## Nom ko'rsatish

Dars nomi bo'sh bo'lsa `title` o'rniga `Guruh nomi · N-dars` ko'rsating (masalan `Ingliz tili · 12-dars`). Dars eslatmasi bildirishnomasi matni ham shunday nom bilan keladi.

## Vaqt to'qnashuvi

`GET /lessons/conflicts/` faqat `scheduled` va `live` darslarni to'qnashuv deb hisoblaydi. Tugagan dars vaqtni band qilmaydi; mijoz o'zi tekshirsa `blocks_slot` ga qarasin.

## Frontend nima qiladi

1. Dars kartasi va materiallar papkasida mavzusiz dars uchun `number` dan nom yasang.
2. `is_missed == true` bo'lsa jadvalda "O'tkazib yuborilgan" belgisini chizing, "Kirish" tugmasini yashiring.
3. Band vaqtni `blocks_slot` bo'yicha hisoblang.

## Bog'liq hujjatlar

- [Darslar](darslar.md)
- [Jadval](jadval.md)
- [Modul indeksi](README.md)
