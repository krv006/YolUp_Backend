# 2026-12-05: o'qituvchi darsga kirsa o'quvchilarga "darsga kirdi, qo'shiling"; darsdan chiqishni tasdiqlash

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Dars boshlandi bildirishnomasi

**Endpointlar:** `POST /api/v1/live/token/` (o'qituvchi), bildirishnomalar va `ws/notifications/`.

**Nima o'zgardi:** darsni faqat o'qituvchi boshlaydi. U kirgan zahoti dars `live` bo'ladi, rejalashtirilgan soatdan oldin kirsa ham. Shu payt guruhning tasdiqlangan o'quvchilariga yangi bildirishnoma (push bilan) keladi: `kind: "lesson.started"`, matn "<O'qituvchi ismi> darsga kirdi. «<dars>» darsiga qo'shiling!", `link_type: "lesson"`, `link_id` — dars id, `data: {lesson_id, course_id, teacher_id}`. O'qituvchi qayta kirsa takrorlanmaydi.

**So'rov/javob farqi:** yangi bildirishnoma turi `lesson.started`. Endpoint javoblari o'zgarmadi.

**Frontend nima qiladi:** `lesson.started` bildirishnomasi bosilganda (va toast'da "Qo'shilish" tugmasi) shu darsga kirish oynasini oching. Bildirishnoma sozlamalarida bu turni o'chirish imkoniyatini qo'shish mumkin (`muted_kinds`).

## 2. Darsdan chiqishni tasdiqlash

**Endpointlar:** `POST /api/v1/live/leave/`, `POST /api/v1/lessons/<id>/finish/` (o'zgarmagan).

**Nima o'zgardi:** backend o'zgarmadi, bu frontend qoidasi. Darsda "orqaga", brauzer/telefon "back" yoki "Chiqish" bosilsa xona darhol yopilmaydi.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:**

- O'qituvchiga "Darsni yakunlaysizmi?" oynasi: "Darsni yakunlash" (`finish` + chiqish), "Shunchaki chiqish" (`leave` + chiqish, dars davom etadi), "Bekor qilish".
- O'quvchiga "Darsdan rostdan ham chiqmoqchimisiz?" oynasi: "Chiqish" (`leave` + chiqish), "Bekor qilish".
- Veb'da `popstate` va `beforeunload`, mobilda back tugmasi va swipe-back ushlanadi. Dars server tomondan tugasa oyna chiqmaydi.

Batafsil: [Jonli darsga ulanish](../api/live/darsga-ulanish.md).

## Tegishli hujjatlar

- [Jonli darsga ulanish](../api/live/darsga-ulanish.md)
- [Darsni yakunlash va bekor qilish](../api/lessons/darsni-yakunlash-va-bekor-qilish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
