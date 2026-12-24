# 2026-12-06: bugungi dars haqida o'quvchilarga xabar (o'qituvchi tanlasa)

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `notify_students` va `lesson.scheduled_today`

**Endpointlar:** `POST /api/v1/lessons/`, bildirishnomalar va `ws/notifications/`.

**Nima o'zgardi:** o'qituvchi bugunga bitta dars qo'shayotganda o'quvchilarga xabar yuborishni tanlashi mumkin. Tanlasa,
guruhning tasdiqlangan o'quvchilariga «Bugun 18:30 da «Kasrlar» darsi bo'ladi.» bildirishnomasi va push boradi.
Takrorlanuvchi seriya va ko'p dars yaratishda yuborilmaydi.

**So'rov/javob farqi:**

- So'rovda ixtiyoriy `notify_students` (bool) maydoni.
- Javobda `students_notified` maydoni (faqat bayroq yuborilganda).
- Yangi bildirishnoma turi `lesson.scheduled_today` (`link_type: "lesson"`).

**Frontend nima qiladi:**

- Dars bugunga va takrorlashsiz qo'shilayotganda formada "O'quvchilarga xabar berilsinmi?" belgisini ko'rsatadi.
- Javobdagi `students_notified` bo'yicha toast chiqaradi.

Batafsil: [Bugungi dars haqida xabar](../api/lessons/bugungi-dars-bildirishnomasi.md).

## Tegishli hujjatlar

- [Bugungi dars haqida xabar](../api/lessons/bugungi-dars-bildirishnomasi.md)
- [Darslar](../api/lessons/darslar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
