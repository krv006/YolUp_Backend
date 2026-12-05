# Imtihonlar (`/api/v1/exams/`)

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md).

## Boshqarish

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/exams/?course=&student=` | `exam.view` | Massiv (`student`: ota-ona uchun) |
| POST | `/api/v1/exams/` | `exam.manage` | `{course, template, title, starts_at \| start_now, sections: [{key, quiz, minutes?}]}` |
| GET | `/api/v1/exams/<id>/` | `exam.view` | Bo'limlari bilan |
| PATCH | `/api/v1/exams/<id>/` | `exam.manage` | `{title?, starts_at?, start_now?}` |
| DELETE | `/api/v1/exams/<id>/` | `exam.manage` | |
| GET | `/api/v1/exams/templates/` | `exam.view` | Shablonlar |
| POST | `/api/v1/exams/templates/` | `exam.manage` | `{name, description?, items, scoring?}` |
| DELETE | `/api/v1/exams/templates/<id>/` | `exam.manage` | |
| POST | `/api/v1/exams/<id>/reminder/` | `exam.view` | `{minutes_before?}` |
| DELETE | `/api/v1/exams/<id>/reminder/` | `exam.view` | |

Ro'yxat maydonlari: `id, course, course_title, title, template_key, engine, starts_at, ends_at, total_minutes, state, server_now, has_reminder, reminder_minutes, my_total, child_result`.

Bo'lim maydonlari: `order, kind, key, group, title, minutes, manual, starts_at, ends_at, quiz` (`quiz` faqat xodimlarga).

Vaqtni hisoblashda qurilma soatiga emas, `server_now` ga tayaning.

## Topshirish (o'quvchi)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/exams/<id>/current/` | `exam.take` | Joriy bo'lim |
| PUT | `/api/v1/exams/<id>/answers/` | `exam.take` | `{answers}` -> `{saved, server_now}` |
| POST | `/api/v1/exams/<id>/next-section/` | `exam.take` | Keyingi bo'limga o'tish |
| POST | `/api/v1/exams/<id>/focus/` | `exam.take` | `{kind: blur \| paste}` -> `{recorded}` |
| POST | `/api/v1/exams/<id>/finish/` | `exam.take` | `{finished_at}` |
| POST | `/api/v1/exams/<id>/mistakes-practice/` | `exam.take` | `{count?, language?}`: xatolar ustida mashq |

## Natijalar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/exams/<id>/results/` | `exam.view` | |
| GET | `/api/v1/exams/<id>/results/<student_id>/` | `exam.view` | |
| GET | `/api/v1/exams/<id>/results/<student_id>/pdf/` | `exam.view` | PDF |
| POST | `/api/v1/exams/<id>/share-results/` | `exam.manage` | `{to: "group_chat"}` |
| POST | `/api/v1/exams/<id>/results/<student_id>/writing-ai/` | `exam.manage` | Writing bo'limini AI baholashga yuborish |
| PUT | `/api/v1/exams/<id>/results/<student_id>/manual/` | `exam.manage` | `{scores: {...}, comment?}` |
