# 2026-12-20: vazifa kartasi va ro'yxat bir xil

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. "Muddati yaqin vazifalar" kartasi ichida bo'sh ro'yxat

**Endpoint:** `GET /api/v1/homework/assignments/`, `GET /api/v1/homework/assignments/<id>/`

**Nima o'zgardi:** o'quvchi bosh sahifasida "1 ta vazifa" ko'rinadi, bosilganda ro'yxat bo'sh. API'da bu karta uchun alohida son yo'q,
uni ilova o'zi hisoblaydi.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:**

- Karta va ichidagi sahifa **bitta ma'lumotdan** va **bitta filtrdan** foydalansin: `can_submit === true` va `due_at` kelajakda, `due_at`
  bo'yicha o'sish tartibida. Sahifada kun chegarasi (masalan faqat bugun yoki 7 kun) bo'lsa, kartada ham o'sha bo'lsin.
- Javob to'g'ridan-to'g'ri massiv, `results` ichida emas.
- Vaqtlar ISO formatda va vaqt mintaqasi bilan keladi, solishtirishdan oldin sana obyektiga o'giring.
- So'rov xatosi bo'sh ro'yxat qilib ko'rsatilmasin: xato matni va "Qayta urinish" chiqsin.
- Bitta vazifa bo'lsa, kartadan to'g'ridan-to'g'ri `assignments/<id>/` ni ochish mumkin.

## 2. Tanlangan o'quvchilarga berilgan vazifa

**Endpoint:** `GET /api/v1/lessons/`, `GET /api/v1/lessons/<id>/`, `GET /api/v1/homework/report/`, `GET /api/v1/courses/<id>/progress/`,
`GET /api/v1/analytics/child/<id>/summary/`

**Nima o'zgardi:** vazifa faqat ba'zi o'quvchilarga berilganda dars kartasi va sonlar uni guruhdagi hammaga ko'rsatardi, ochilganda esa
`404` edi. Endi vazifa berilmagan o'quvchida u hech qayerda chiqmaydi. Hisobotdagi `assignments_total` qoralamalarni ham sanamaydi.

**So'rov/javob farqi:** maydonlar o'zgarmagan. Dars kartasida `assignment` bunday o'quvchiga `null`.

**Frontend nima qiladi:** `assignment: null` bo'lsa dars kartasida vazifa qatorini yashiring.

## Tegishli hujjatlar

- [Vazifalar](../api/homework/vazifalar.md)
- [Guruhlarga berish](../api/homework/guruhlarga-berish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
