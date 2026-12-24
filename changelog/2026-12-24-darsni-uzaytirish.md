# 2026-12-24: jonli darsni uzaytirish

**Holat: deploy qilingan (2026-12-24).**

## 1. Uzaytirish va keyingi darslarni surish

**Endpoint:** `POST /api/v1/lessons/<id>/extend/` (yangi)

**Nima o'zgardi:** o'qituvchi jonli darsni uzaytiradi; ustiga chiqib qolgan keyingi darslari shuncha suriladi va o'sha guruhlarga xabar ketadi.

**So'rov/javob farqi:** yangi endpoint. Dars obyektida yangi `ends_at` maydoni (rejadagi tugash vaqti).

**Frontend nima qiladi:** uzaytirish oynasi va tugmalarini qo'shing. So'rovda `current_duration_min` yuboring. Dars taymerini `ends_at` bo'yicha ko'rsating.

## 2. "Davom ettirasizmi?" so'rovi

**Nima o'zgardi:** dars tugashiga 10 daqiqa qolganda o'qituvchiga `kind: "lesson.ending_soon"` bildirishnomasi keladi.

**Frontend nima qiladi:** shu `kind` kelganda oynani oching (`data.extend_options`).

## 3. Avtomatik yakunlash chegarasi

**Nima o'zgardi:** javobsiz qolgan jonli dars endi birinchi boshlanishdan `duration_min + 60` daqiqada yopiladi (ilgari `+180`).

**Frontend nima qiladi:** hech narsa.

## Tegishli hujjatlar

- [Darsni uzaytirish](../api/lessons/darsni-uzaytirish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
