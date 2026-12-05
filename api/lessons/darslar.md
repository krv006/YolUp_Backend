# Darslar

Dars ro'yxati, yaratish, ko'rish, tahrirlash va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/` | kirgan | Sahifalangan. `?course=&status=&student=&starts_at__gte=&starts_at__lte=&ordering=`; standart tartib `-starts_at` (yangisi birinchi) |
| POST | `/api/v1/lessons/` | `lesson.schedule` | `{course, title, note, starts_at, duration_min, quiz?, recurrence?}` |
| GET | `/api/v1/lessons/<id>/` | kirgan | |
| PUT, PATCH | `/api/v1/lessons/<id>/?scope=one\|series` | `lesson.edit` | |
| DELETE | `/api/v1/lessons/<id>/?scope=one\|series` | `lesson.edit` | |

## Dars maydonlari

Dars maydonlari: `id, course, course_title, title, note, starts_at, duration_min, status, room_name, created_at, avg_rating, rating_count, quiz (faqat yozishda), quiz_id, recurrence, recurrence_id, students_count, participants_count, attendance_rate, joined_count, focus_exits, assignment, my_rating, attended, recording_active, recording_started_at, post_recording, attendance_opens_at, has_reminder, reminder_minutes`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `scope` `one` yoki `series` emas; maydon xatosi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh egasi dars qo'sha yoki tahrirlay oladi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
