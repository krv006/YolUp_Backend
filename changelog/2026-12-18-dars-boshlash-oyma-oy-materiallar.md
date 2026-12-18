# 2026-12-18: vaqti kelmagan darsni boshlab bo'lmaydi, "Dars ketmoqda" qotib qolmaydi, materiallar oyma-oy

**Holat: main** (PR #3 `main` ga qo'shilgan; productionga chiqqani alohida tasdiqlanmagan).

## 1. Vaqti kelmagan darsni boshlab bo'lmaydi

**Endpointlar:** `POST /api/v1/live/token/`.

**Nima o'zgardi:** o'qituvchi rejalashtirilgan darsni boshlanish vaqtidan ko'pi bilan **30 daqiqa oldin** boshlay oladi
(16:00 dagi darsga 15:30 dan). Undan ertaroq `token` so'ralsa dars `scheduled` bo'lib qoladi va `400` qaytadi. Kuni o'tib
ketgan (kechikkan) darsni boshlash avvalgidek ishlaydi. O'quvchi uchun qoida o'zgarmadi: dars `live` bo'lgandan keyin kiradi.

**So'rov/javob farqi:** yangi `400`:

```json
{"success": false, "error": {"code": "invalid", "message": "Dars vaqti hali kelmagan. Darsni boshlanishiga 30 daqiqa qolganda boshlay olasiz.", "details": {}}}
```

**Frontend nima qiladi:** `status == "scheduled"` va `starts_at` dan 30 daqiqadan ko'p oldin bo'lsa "Kirish" tugmasini
o'chirib qo'ying (yoki "Dars HH:MM da boshlanadi" deb ko'rsating). `400` kelsa `error.message` ni toast qilib ko'rsating.
**Buzuvchi o'zgarish:** avval kelajakdagi darsni ham boshlash mumkin edi.

## 2. "Dars ketmoqda" holatida qotib qolish

**Endpointlar:** `GET /api/v1/schedule/`, `GET /api/v1/lessons/`, `lesson.status`.

**Nima o'zgardi:** o'qituvchi darsni qayta-qayta kirsa, avtomatik yakunlash taymeri har safar yangilanardi va dars soatlab
`live` bo'lib qolishi mumkin edi (jadvalda kechki soatda ham "Dars ketmoqda"). Endi dars birinchi marta boshlanganidan
`duration_min` + 3 soat o'tsa, qayta kirishdan qat'i nazar, avtomatik `finished` bo'ladi (xona yopiladi, yozuv yakunlanadi).

**So'rov/javob farqi:** yo'q (yangi maydon javobda ko'rinmaydi).

**Frontend nima qiladi:** hech narsa.

## 3. Materiallar oyma-oy

**Endpointlar:** `GET /api/v1/materials/courses/<course_id>/lessons/`.

**Nima o'zgardi:** javobga `months` qo'shildi: guruhdagi barcha oylarning xulosasi (yangidan eskiga). Ixtiyoriy `?month=YYYY-MM`
berilsa `lessons` faqat shu oy darslarini qaytaradi (`months` baribir hamma oyni ko'rsatadi). Oy chegarasi Toshkent
vaqtida hisoblanadi. `month` berilmasa `lessons` avvalgidek hamma darsni qaytaradi.

**So'rov/javob farqi:**

```json
{
  "months": [
    {"month": "2027-01", "lesson_count": 4, "video_count": 0, "file_count": 0},
    {"month": "2026-12", "lesson_count": 12, "video_count": 1, "file_count": 3}
  ],
  "course": {...}, "general": {...}, "lessons": [...]
}
```

`month` noto'g'ri bo'lsa (`2026-13`, `dekabr`) `400`, `details.month`.

**Frontend nima qiladi:** oy sarlavhasini ("Dekabr 2026 · 12 ta dars, 1 ta video") `months` dan chizing, oy ochilganda
`?month=2026-12` bilan shu oy darslarini so'rang. Hamma darsni birdan yuklash shart emas.

## Tegishli hujjatlar

- [Jonli darsga ulanish](../api/live/darsga-ulanish.md)
- [Material papkalari](../api/materials/papkalar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
