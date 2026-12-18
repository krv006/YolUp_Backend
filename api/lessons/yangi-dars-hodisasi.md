# Yangi dars qo'shilganda o'quvchilarga hodisa

Guruhga yangi dars (yoki bir nechta dars) qo'shilganda guruhning tasdiqlangan o'quvchilariga bitta bildirishnoma boradi. O'quvchining jadvali va dars ro'yxati jonli yangilanadi, qayta kirish shart emas.

## Qachon yuboriladi

| Amal | Natija |
|---|---|
| `POST /api/v1/lessons/` (bitta dars) | bitta hodisa |
| `POST /api/v1/lessons/` + `recurrence` (haftalik seriya) | butun seriya uchun bitta hodisa |
| `POST /api/v1/lessons/bulk/` | butun to'plam uchun bitta hodisa |

Bugunga qo'shilgan dars uchun o'qituvchi `notify_students: true` yuborgan bo'lsa, faqat [bugungi dars xabari](bugungi-dars-bildirishnomasi.md) boradi. Ikkinchi xabar yuborilmaydi.

## Bildirishnoma

| `kind` | `description` (namuna) | `link_type` | `link_id` |
|---|---|---|---|
| `lesson.scheduled` | `«Fizika» guruhiga yangi dars qo'shildi: 21.12 18:30.` | `lesson` | birinchi dars id |

- Bir nechta dars bo'lsa matn: `«Fizika» guruhiga 3 ta yangi dars qo'shildi (birinchisi 21.12 18:30).`
- Vaqt mahalliy vaqtda (Toshkent).
- `data`: `{course_id, lesson_ids}` (ko'pi bilan 50 ta id).
- Foydalanuvchi bu turni `muted_kinds` orqali o'chirgan bo'lsa, unga bormaydi.

## Frontend nima qiladi

`lesson.scheduled` WebSocket orqali kelganda jadval va dars ro'yxatini qayta so'rang (`GET /api/v1/schedule/`, `GET /api/v1/lessons/`).

## Bog'liq hujjatlar

- [Darslar](darslar.md)
- [Darslarni ommaviy rejalashtirish](dars-rejalashtirish.md)
- [Modul indeksi](README.md)
