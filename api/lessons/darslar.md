# Darslar

Dars ro'yxati, yaratish, ko'rish, tahrirlash va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/` | kirgan | Sahifalangan. `?course=&status=&student=&starts_at__gte=&starts_at__lte=&ordering=`; standart tartib `-starts_at` (yangisi birinchi); `ordering=relevance`: hozirgi dars tepada (pastga qarang) |
| POST | `/api/v1/lessons/` | `lesson.schedule` (`duration_min`: 1-720 daqiqa; bo'lmasa `400`) | `{course, title, note, starts_at, duration_min, quiz?, recurrence?, notify_students?}` ([bugungi dars haqida xabar](bugungi-dars-bildirishnomasi.md)) |
| GET | `/api/v1/lessons/<id>/` | kirgan | |
| PUT, PATCH | `/api/v1/lessons/<id>/?scope=one\|series` | `lesson.edit` | |
| DELETE | `/api/v1/lessons/<id>/?scope=one\|series` | `lesson.edit` | |

## Dars vaqti o'tgan bo'lmaydi

`starts_at` hozirgi vaqtdan oldin bo'lsa `400` (`details.starts_at`). Qoida yangi darsga ham, mavjud darsni ko'chirishga ham tegishli.

- O'tgan darsning nomi yoki izohini tahrirlashda eski `starts_at` ni o'zgartirmay yuborish mumkin.
- `scope=series` bilan surganda seriyaning birorta kelgusi darsi o'tgan vaqtga tushsa, hech qaysi dars o'zgarmaydi (`400`).

## `ordering=relevance`

Guruh chatidagi "Darslar" kabi ro'yxatlar uchun: hozirgi dars eng tepada turadi.

1. Jonli (`live`) darslar.
2. Bugundan boshlab rejalashtirilgan (`scheduled`) darslar, eng yaqini birinchi.
3. Qolganlari (tugagan, bekor qilingan, o'tib ketgan), eng yangisi birinchi.

Boshqa filtrlar (`course`, `starts_at__gte` va hokazo) bilan birga ishlaydi. `ordering=starts_at` va `-starts_at` o'zgarmadi (kalendar uchun).

## Dars maydonlari

Dars maydonlari: `id, course, course_title, title, note, starts_at, duration_min, ends_at, began_at, status, room_name, created_at, avg_rating, rating_count, quiz (faqat yozishda), quiz_id, recurrence, recurrence_id, students_count, participants_count, attendance_rate, joined_count, focus_exits, assignment, my_rating, attended, recording_active, recording_started_at, post_recording, attendance_opens_at, has_reminder, reminder_minutes, number, is_missed, blocks_slot` ([dars raqami va belgilari](dars-raqami-va-holat-belgilari.md)).

## Dars yozuvi bormi (2026-12-28)

- `has_recording`: yozuv bor. Materiallardagi `has_recording` bilan doim bir xil. O'quvchi va ota-onaga faqat tayyor yozuvda `true`.
- `recording_status`: `recording` (dars ketyapti, yozilmoqda), `processing` (tayyorlanmoqda), `ready`, `failed` (yozilmadi) yoki `null`. O'quvchi va ota-onaga faqat `ready` yoki `null`.

## Haqiqiy boshlanish va yozuv belgisi (2026-12-24)

- `began_at`: dars **haqiqatda** boshlangan vaqt (birinchi marta jonli bo'lgan payt). Boshlanmagan darsda `null`. O'qituvchi qayta kirsa o'zgarmaydi: dars taymerini shundan sanang.
- `recording_active`: "REC" belgisi shunga qarab ko'rsatiladi. Endi yozuv holati ochiq qolgani yetarli emas: serverga oxirgi **5 daqiqada** bo'lak kelgan bo'lsa (yoki server yozuvi ishlayotgan bo'lsa) `true`. Yozuv to'xtatilib yakunlanmasa belgi o'zi o'chadi. Yuklangan har tur uchun `finalize` yuborilsa darhol `false` bo'ladi (2026-12-24).

## Boshlangan dars (2026-12-22)

- Vaqt va guruhni faqat **rejalashtirilgan** (`scheduled`) darsda o'zgartirish mumkin. Boshlangan, tugagan yoki bekor qilingan darsda `400` (`details.starts_at` yoki `details.course`). Nom va izoh o'zgaradi.
- Jonli dars o'chirilmaydi (`400`): avval [yakunlang](darsni-yakunlash-va-bekor-qilish.md).
- Dars boshqa guruhga ko'chirilsa, eski guruhga berilgan test, vazifa va materiallar o'sha guruhda qoladi, darsdan esa ajratiladi (`quiz_id` va `assignment` `null` bo'ladi).

## Guruhga xabar

| Amal | `kind` | Kimga |
|---|---|---|
| Vaqt o'zgardi (seriyada ham bitta xabar) | `lesson.rescheduled` | o'quvchilar va tasdiqlangan ota-onalar |
| Kelgusi dars o'chirildi yoki bekor qilindi | `lesson_cancelled` | o'quvchilar va tasdiqlangan ota-onalar |

Ikkalasida `link_type: "lesson"`, `data: {lesson_id, course_id}`. Vaqt ko'chsa dars eslatmalari yangi vaqt bo'yicha qaytadan yuboriladi.

> Admin tasdig'i olib tashlangan o'qituvchi bu endpointlarni o'qiy ham olmaydi (`403`, 2026-12-22).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `scope` `one` yoki `series` emas; `starts_at` o'tgan vaqt; maydon xatosi; boshlangan darsning vaqti yoki guruhi o'zgartirilmoqda; jonli dars o'chirilmoqda |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh egasi dars qo'sha yoki tahrirlay oladi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
