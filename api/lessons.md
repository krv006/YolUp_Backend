# Guruhlar, darslar, jadval, davomat, klublar

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md).

## Jadval

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/schedule/?from=&to=` | kirgan | `from` va `to` shart, oraliq 100 kundan oshmaydi; `?course=`, `?student=` (ota-ona). Javob `{from, to, count, results}`, `results[].type`: `lesson` yoki `quiz` |

## Guruhlar (kurslar)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/courses/` | kirgan | Sahifalangan. `?kind=` standart `group`; `club` yoki `all` |
| POST | `/api/v1/courses/` | `course.create` | Guruh yaratish |
| GET | `/api/v1/courses/<id>/` | kirgan | |
| PUT, PATCH | `/api/v1/courses/<id>/` | `course.edit` | |
| DELETE | `/api/v1/courses/<id>/` | `course.edit` | |
| GET | `/api/v1/courses/subjects/` | kirgan | Fanlar ro'yxati |
| GET | `/api/v1/courses/catalog/` | `course.enroll` | Katalog |
| POST | `/api/v1/courses/join/` | `course.enroll` | `{code}` -> `{course_id, status: joined \| pending}` |
| GET | `/api/v1/courses/requests/` | `course.edit` | Qo'shilish so'rovlari |
| POST | `/api/v1/courses/requests/respond/` | `course.edit` | `{enrollment_id, action}` |
| POST | `/api/v1/courses/<id>/enroll/` | `course.enroll` | `{student_id?}` (yoki `student`) -> `201` yoki `200` |
| POST | `/api/v1/courses/<id>/unenroll/` | `course.enroll` | `{student_id?}` -> `{removed}` |
| GET, POST, DELETE | `/api/v1/courses/<id>/invite-link/` | `course.edit` (guruh o'qituvchisi) | POST `{require_approval?, expires_in_days?}` (eski havola bekor bo'ladi). Javob `{code, url, expires_at, require_approval}` |
| GET | `/api/v1/courses/<id>/students/` | guruh o'qituvchisi yoki admin | `?with_presence=1` -> `[{id, name, username, avatar, is_online, last_seen}]` |
| GET | `/api/v1/courses/<id>/search-students/?q=` | guruh o'qituvchisi yoki admin | Qo'shish uchun o'quvchi qidirish |
| POST | `/api/v1/courses/<id>/schedule/` | `lesson.schedule` | Takroriy darslar: `{title?, days: [0-6], start_time, end_time, weeks: 1-52, start_date, note?}` |
| GET | `/api/v1/courses/<id>/attendance/summary/?range=all\|30d\|month` | `attendance.view` | |
| GET | `/api/v1/courses/<id>/progress/?range=&month=YYYY-MM` | `course.edit` | |
| GET | `/api/v1/courses/<id>/students/<student_id>/progress/` | `course.edit` | |
| PUT | `/api/v1/courses/<id>/students/<student_id>/payments/<YYYY-MM>/` | `course.edit` | `{amount?, note?}`: oylik to'lovni belgilash |
| DELETE | `/api/v1/courses/<id>/students/<student_id>/payments/<YYYY-MM>/` | `course.edit` | |

Guruh maydonlari: `id, teacher, title, subject, subject_label, description, is_active, student_count, my_status, is_language_subject, created_at, lessons_per_week (1-14), monthly_fee, avatar (multipart), kind, payment_day (1-28), payment_reminder_days, unpaid_count, overdue_count`.

## Darslar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/` | kirgan | Sahifalangan. `?course=&status=&student=&starts_at__gte=&starts_at__lte=&ordering=`; standart tartib `-starts_at` (yangisi birinchi) |
| POST | `/api/v1/lessons/` | `lesson.schedule` | `{course, title, note, starts_at, duration_min, quiz?, recurrence?}` |
| POST | `/api/v1/lessons/bulk/` | `lesson.schedule` | `{course, lessons: [...]}` (ko'pi bilan 50) |
| GET | `/api/v1/lessons/conflicts/?start=&duration=&exclude=` | o'qituvchi | `{has_conflict, lessons}` |
| GET | `/api/v1/lessons/<id>/` | kirgan | |
| PUT, PATCH | `/api/v1/lessons/<id>/?scope=one\|series` | `lesson.edit` | |
| DELETE | `/api/v1/lessons/<id>/?scope=one\|series` | `lesson.edit` | |
| POST | `/api/v1/lessons/<id>/cancel/?scope=` | `lesson.cancel` | Javobda `cancelled_count` ham keladi |
| POST | `/api/v1/lessons/<id>/finish/` | `lesson.finish` | `{recording_title?, post_recording?}` |
| POST | `/api/v1/lessons/<id>/rate/` | `lesson.rate` | `{stars: 1-5, description?}` -> `201` yoki `200` |
| GET | `/api/v1/lessons/<id>/ratings/` | kirgan | |
| GET | `/api/v1/lessons/<id>/waiting/` | dars ishtirokchilari | `{waiting_count, total_count, students}` (`students` o'qituvchiga) |
| POST | `/api/v1/lessons/<id>/reminder/` | kirgan | `{minutes_before?: 1-1440}` |
| DELETE | `/api/v1/lessons/<id>/reminder/` | kirgan | |

Dars maydonlari: `id, course, course_title, title, note, starts_at, duration_min, status, room_name, created_at, avg_rating, rating_count, quiz (faqat yozishda), quiz_id, recurrence, recurrence_id, students_count, participants_count, attendance_rate, joined_count, focus_exits, assignment, my_rating, attended, recording_active, recording_started_at, post_recording, attendance_opens_at, has_reminder, reminder_minutes`.

## Dars doskasi (darsdan keyin ko'rish)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/<id>/board/` | kirgan | Doska sahifalari |
| GET | `/api/v1/lessons/<id>/board/pdf/` | kirgan | PDF |
| GET | `/api/v1/lessons/<id>/board/preview/<index>/?t=` | imzolangan havola | Sahifa rasmi, sarlavhasiz ochiladi |

Dars davomidagi doska: [live.md](live.md).

## Dars yozuvlari

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/<id>/recording/` | dars ishtirokchilari | Yozuv holati (quyida) |
| DELETE | `/api/v1/lessons/<id>/recording/` | dars o'qituvchisi | |
| GET | `/api/v1/lessons/<id>/recording/stream/?t=` | imzolangan havola | Video, `Range` qo'llab-quvvatlanadi (`206`) |
| GET, PATCH | `/api/v1/lessons/<id>/recording-choice/` | dars o'qituvchisi | PATCH `{post_recording: bool}`. Javob `{post_recording: true \| false \| null, decided}` (`null`: hali tanlanmagan) |
| POST | `/api/v1/lessons/<id>/recording/share/` | dars o'qituvchisi | `201 {ok, message_id}`: yozuvni chatga yuborish |
| POST | `/api/v1/lessons/<id>/recording/video/` | dars o'qituvchisi | multipart `chunk, started_at?, session?, index?` -> `204` |
| POST | `/api/v1/lessons/<id>/recording/video/finalize/` | dars o'qituvchisi | `204` |
| POST | `/api/v1/lessons/<id>/recording/audio/` | dars o'qituvchisi | multipart `chunk, started_at?, session?, index?` -> `204` |
| POST | `/api/v1/lessons/<id>/recording/audio/finalize/` | dars o'qituvchisi | `204` |

Yozuv holati asosiy maydonlari: `lesson_id, title, status, ready, post_to_chat, created_at, ended_at, error, stream_url, thumbnail_url` va statistika/doska maydonlari.

- `status: "converting"` bo'lsa yozuv hali tayyorlanmoqda: `stream_url` `null`.
- `stream_url` imzolangan va muddatli (3 soat), to'g'ridan-to'g'ri `<video src>` ga qo'yiladi. Eskirsa `recording/` ni qayta so'rang.

## Davomat

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/attendance/?lesson=&student=&course=&from=&to=` | `attendance.view` | Sahifalangan |
| GET | `/api/v1/attendance/<id>/` | `attendance.view` | |
| PATCH | `/api/v1/attendance/<id>/` | shu dars o'qituvchisi | `{teacher_note? (2000 gacha), late_reason? (200 gacha)}` |

Maydonlar: `id, lesson, lesson_title, student, joined_at, left_at, minutes, attention_total, attention_answered, focus_exits, focus, focus_alert, focus_percent, teacher_note, late_reason`.

## Klublar (speaking club)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/clubs/` | `course.view` | Massiv. O'qituvchi o'z klublarini, o'quvchi a'zo bo'lganlarini, ota-ona farzandinikini ko'radi |
| POST | `/api/v1/clubs/` | o'qituvchi | `{title, description?, subject?, course_ids?, student_ids?}` |
| GET | `/api/v1/clubs/<id>/` | `course.view` | Qo'shimcha: `members_count, chat_room_id` |
| PATCH | `/api/v1/clubs/<id>/` | klub egasi | `{title?, description?}` |
| DELETE | `/api/v1/clubs/<id>/` | klub egasi | `204` |
| GET | `/api/v1/clubs/<id>/members/` | `course.view` | A'zolar (foydalanuvchilar massivi) |
| POST | `/api/v1/clubs/<id>/members/` | klub egasi | `{course_ids?, student_ids?}` |
| DELETE | `/api/v1/clubs/<id>/members/<student_id>/` | klub egasi | |

Klub guruh infratuzilmasidan foydalanadi: darslar, davomat, chat va yozuvlar shu guruh endpointlari orqali.
