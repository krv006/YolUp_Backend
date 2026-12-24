# 2026-12-18: bir xil nomli test saqlanmaydi, yopilgan seanslar "Faol emas" bo'lib ko'rinadi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Test nomi takrorlanmaydi

**Endpointlar:** `POST /api/v1/quizzes/`, `PATCH /api/v1/quizzes/<id>/`, fayldan import, AI va bankdan test yaratish.

**Nima o'zgardi:** o'qituvchida bir xil nomli test bo'lmaydi. Nom (`title`, bo'sh bo'lsa `topic`) uning boshqa testida
bor bo'lsa, test saqlanmaydi va o'qituvchi boshqa nom qo'yishi kerak. Nomga raqam qo'shilmaydi. Katta-kichik harf
farqlanmaydi. AI testida nom so'rov paytida tekshiriladi; fonda tayyor bo'lgan test nomi band bo'lib qolsa, qoralama
qoladi va nomi o'zgartirilmaguncha e'lon qilinmaydi. Guruhga berilgan nusxalar asl nomni saqlaydi.

**So'rov/javob farqi:** band nomda `400`:

```json
{"success": false, "error": {"code": "invalid", "message": "«Kamron» nomli test sizda allaqachon bor. Boshqa nom qo'ying.",
 "details": {"title": "«Kamron» nomli test sizda allaqachon bor. Boshqa nom qo'ying."}}}
```

**Frontend nima qiladi:** `details.title` xatosini nom maydoni ostida ko'rsating. **Buzuvchi o'zgarish:** avval bir xil
nom bilan saqlash mumkin edi.

## 2. Yopilgan seanslar ro'yxatda "Faol emas" bo'lib turadi

**Endpointlar:** `GET /api/v1/auth/sessions/`.

**Nima o'zgardi:** "Boshqa qurilmalardan chiqish" (`POST /api/v1/auth/sessions/logout-others/`), bitta seansni yopish
yoki chiqishdan keyin qurilma ro'yxatdan yo'qolmaydi: 30 kun davomida yopilgan holatda ko'rinadi. Avval faqat ochiq
seanslar qaytardi.

**So'rov/javob farqi:** har qatorda yangi `active: bool` va `revoked_at` (yopilgan vaqt yoki `null`). Avval ochiq
seanslar, keyin yopilganlar keladi.

```json
[
  {"id": "...", "device": "Chrome · Windows", "last_active": "...", "is_current": true, "active": true, "revoked_at": null},
  {"id": "...", "device": "Chrome · SM-A546B", "last_active": "...", "is_current": false, "active": false, "revoked_at": "2026-12-18T10:00:00+05:00"}
]
```

**Frontend nima qiladi:** `active: false` qatorni "Faol emas" deb ko'rsating va unda "Chiqarish" tugmasini yashiring.
**Buzuvchi o'zgarish:** ro'yxatdagi hamma qatorni ochiq deb hisoblaydigan eski mijoz yopilgan qurilmalarni ham ochiq
ko'rsatadi (ularni `DELETE` qilish `404`).

## 3. Sanalar Toshkent vaqtida

**Endpointlar:** `POST /api/v1/courses/<id>/schedule/` (`start_date`).

**Nima o'zgardi:** "boshlanish sanasi o'tgan bo'lmasin" tekshiruvi Toshkent sanasi bilan solishtiradi. Avval tun
00:00-05:00 oralig'ida kechagi sana ham qabul qilinardi.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** hech narsa.

## Tegishli hujjatlar

- [Faol seanslar](../api/auth/seanslar.md)
- [Testlar](../api/quizzes/testlar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
