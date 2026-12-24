# 2026-12-22: yangi bildirishnomalar

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yangi turlar

**Kanal:** `ws/notifications/`, push va `GET /api/v1/notifications/`

| `kind` | Qachon | Kimga | Havola |
|---|---|---|---|
| `lesson.rescheduled` | Dars vaqti o'zgardi (seriyada bitta xabar) | o'quvchilar, tasdiqlangan ota-onalar | `lesson` |
| `exam_rescheduled` | Imtihon vaqti o'zgardi yoki darhol boshlandi | o'quvchilar | `exam` |
| `exam_cancelled` | Kelgusi imtihon o'chirildi | o'quvchilar | yo'q |
| `course_deleted` | Guruh yoki klub o'chirildi | a'zolar, tasdiqlangan ota-onalar | yo'q |

Kelgusi dars o'chirilsa ham endi `lesson_cancelled` boradi.

**Frontend nima qiladi:** `lesson.rescheduled` va `exam_rescheduled` da jadvalni, `course_deleted` da guruhlar va chat ro'yxatini qayta so'rang. Havolasiz xabar bosilganda sahifa ochmang.

## 2. Test haqida xabar

**Nima o'zgardi:** `opens_at` kelajakda bo'lgan test uchun `new_quiz` test ochilganda boradi, yaratilganda emas.

**Frontend nima qiladi:** hech narsa.

## 3. Eslatmalar

**Nima o'zgardi:** dars, imtihon yoki vazifa muddati ko'chsa eslatma yangi vaqt bo'yicha qaytadan keladi. Qayta topshirish so'ralgan o'quvchi ham vazifa eslatmasini oladi.

**Frontend nima qiladi:** hech narsa.

## 4. Email bildirishnoma

**Nima o'zgardi:** faqat tasdiqlangan email manziliga yuboriladi.

**Frontend nima qiladi:** `notify_email` yoniq, `email_verified: false` bo'lsa emailni tasdiqlashni taklif qiling.

**So'rov/javob farqi:** yo'q (yangi `kind` qiymatlaridan tashqari).

## Tegishli hujjatlar

- [Bildirishnomalar ro'yxati](../api/notifications/inbox.md)
- [Darslar](../api/lessons/darslar.md)
- [Imtihonlar](../api/exams/imtihonlar.md)
- [Testlar](../api/quizzes/testlar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
