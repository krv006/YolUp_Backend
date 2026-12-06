# Bugungi dars haqida o'quvchilarga xabar

O'qituvchi bugungi kunga bitta dars qo'shayotganda o'quvchilarga xabar yuborish-yubormaslikni o'zi tanlaydi.

## So'rov

`POST /api/v1/lessons/` ga ixtiyoriy maydon qo'shildi:

| Maydon | Turi | Ma'nosi |
|---|---|---|
| `notify_students` | bool, standart `false` | `true` bo'lsa va dars bugunga qo'shilsa, guruhning tasdiqlangan o'quvchilariga bildirishnoma va push yuboriladi |

Xabar quyidagi hollarda yuborilmaydi:

- dars boshqa kunga qo'shilgan bo'lsa (`students_notified: 0` qaytadi);
- takrorlanuvchi seriya yaratilsa (`recurrence` bilan);
- ko'p dars yaratilsa (`/lessons/bulk/`).

Bayroq faqat bitta dars yaratishda ishlaydi.

## Javob

Odatdagi dars obyekti qaytadi. `notify_students` yuborilgan bo'lsa, javobga qo'shimcha maydon qo'shiladi:

| Maydon | Ma'nosi |
|---|---|
| `students_notified` | Nechta o'quvchiga xabar ketdi (`0` — dars bugun emas yoki guruhda tasdiqlangan o'quvchi yo'q) |

## Bildirishnoma

| `kind` | `description` (namuna) | `link_type` | `link_id` |
|---|---|---|---|
| `lesson.scheduled_today` | `Bugun 18:30 da «Kasrlar» darsi bo'ladi.` | `lesson` | dars id |

- Vaqt o'quvchilarga mahalliy vaqtda (Toshkent, `HH:MM`) ko'rsatiladi.
- Sarlavha — dars nomi; nom bo'lmasa, guruh nomi.
- `data`: `{lesson_id, course_id, starts_at}`.
- Foydalanuvchi bu turni `muted_kinds` orqali o'chirib qo'ygan bo'lsa, xabar unga bormaydi.

## Frontend oqimi

1. Dars qo'shish formasida sana bugun va "takrorlash" o'chiq bo'lsa, "O'quvchilarga xabar berilsinmi?" belgisi chiqadi.
   Uni ikki tugmali so'rov ko'rinishida ham qilish mumkin: "Xabar yuborish" va "Yubormaslik".
2. Tanlov `notify_students` sifatida yuboriladi.
3. Javobda `students_notified > 0` bo'lsa, toast chiqadi: «Dars qo'shildi, N ta o'quvchiga xabar yuborildi».

## Bog'liq hujjatlar

- [Darslar](darslar.md)
- [Modul indeksi](README.md)
