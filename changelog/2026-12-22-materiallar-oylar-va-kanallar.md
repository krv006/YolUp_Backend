# 2026-12-22: materiallar: oylar kurs boshidan, kanal fayllari bo'limi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Oylar tartibi

**Endpointlar:** `GET /api/v1/materials/courses/<course_id>/lessons/`

**Nima o'zgardi:** oylar va darslar kurs boshlangan oydan oxirigacha, eskidan yangiga keladi.

**So'rov/javob farqi:** `months` va `lessons` tartibi teskarisiga o'zgardi; `months[]` ga `year` va `label` ("Yanvar 2027") qo'shildi. **Buzuvchi o'zgarish.**

**Frontend nima qiladi:** ro'yxatni ilovada qayta aylantirmang, oy nomi uchun `label` ni ko'rsating. Ochilganda joriy oyni tanlang.

## 2. Kanal fayllari

**Endpointlar:** `GET /api/v1/materials/channels/`, `GET /api/v1/materials/channels/<channel_id>/`

**Nima o'zgardi:** kanallarga yuborilgan fayllar "Materiallar" sahifasida alohida bo'lim bo'ladi.

**So'rov/javob farqi:** yangi endpointlar.

**Frontend nima qiladi:** guruhlar yonida kanallar bo'limini qo'shing; `can_download: false` da yuklab olish tugmasini yashiring.

## 3. Serverda qolmagan fayl

**Endpointlar:** `GET /api/v1/materials/<id>/file/` va boshqa fayl manzillari

**Nima o'zgardi:** yozuvi bor, lekin fayli qolmagan bo'lsa aniq javob keladi.

**So'rov/javob farqi:** `404` (ilgari umumiy server xatosi).

**Frontend nima qiladi:** "Fayl topilmadi" matnini ko'rsating.

## 4. Fayl nomi

**Endpointlar:** fayl yuboriladigan va yuklab olinadigan hamma joy

**Nima o'zgardi:** foydalanuvchi yuklagan asl nom saqlanadi.

**So'rov/javob farqi:** `name` asl nom bilan bir xil.

**Frontend nima qiladi:** o'zgarish shart emas.

## Tegishli hujjatlar

- [Material papkalari](../api/materials/papkalar.md)
- [Kanal materiallari](../api/materials/kanallar.md)
- [Material fayllari](../api/materials/fayllar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
