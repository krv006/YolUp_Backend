# Darslarni ommaviy rejalashtirish

Takroriy jadval, bir nechta darsni birdan qo'shish va vaqt to'qnashuvini tekshirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/courses/<id>/schedule/` | `lesson.schedule` | Takroriy darslar: `{title?, days: [0-6], start_time, end_time, weeks: 1-52, start_date, note?}` |
| POST | `/api/v1/lessons/bulk/` | `lesson.schedule` | `{course, lessons: [...]}` (ko'pi bilan 50) |
| GET | `/api/v1/lessons/conflicts/?start=&duration=&exclude=` | o'qituvchi | `{has_conflict, lessons}` |

## O'tgan vaqt

O'tgan vaqtga dars yaratilmaydi: `start_date` bugundan oldin bo'lsa `400`; bugungi kunning soati o'tib ketgan bo'lsa, shu kun
o'tkazib yuboriladi. `lessons/bulk/` da bitta dars o'tgan vaqtda bo'lsa ham hech biri yaratilmaydi.

## Dars maydonlari

Dars maydonlari: `id, course, course_title, title, note, starts_at, duration_min, status, room_name, created_at, avg_rating, rating_count, quiz (faqat yozishda), quiz_id, recurrence, recurrence_id, students_count, participants_count, attendance_rate, joined_count, focus_exits, assignment, my_rating, attended, recording_active, recording_started_at, post_recording, attendance_opens_at, has_reminder, reminder_minutes`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Hech qanday dars chiqmaydi; takroriy dars yarim tundan o'tadi; ro'yxat bo'sh yoki 50 tadan ko'p; `start` yoki `duration` (1-1440) noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh egasi; to'qnashuv tekshiruvi faqat o'qituvchi uchun |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
