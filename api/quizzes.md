# Testlar (`/api/v1/quizzes/`) va o'quvchi AI

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md).

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

## Testlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/quizzes/` | `quiz.view` | `?course=&lesson=&subject=&status=&is_copy=&search=&ordering=created_at\|due_at\|opens_at` |
| POST | `/api/v1/quizzes/` | `quiz.create` + xizmat | `course, subject, lesson, topic` (shart), `title, description, due_at, opens_at, questions, groups, student_ids, time_limit_minutes` (1-600), `max_attempts` (1-20), `questions_per_attempt, status`. `status: draft` bo'lsa `questions` bo'sh bo'lishi mumkin |
| GET | `/api/v1/quizzes/<id>/` | `quiz.view` | O'qituvchi va admin to'liq ko'radi, boshqalar topshirish uchun variantini (`group_avg_percentage` bilan) |
| PATCH | `/api/v1/quizzes/<id>/` | `quiz.create` | |
| DELETE | `/api/v1/quizzes/<id>/` | `quiz.create` | |
| POST | `/api/v1/quizzes/<id>/publish/` | `quiz.create` | E'lon qilish; kamida 1 ta savol kerak |
| POST | `/api/v1/quizzes/<id>/assign/` | `quiz.create` + xizmat | Guruhga nusxalab berish: `{course, opens_at?, due_at?, student_ids?, time_limit_minutes?, max_attempts?, questions_per_attempt?}` -> `201` nusxa. Asl test o'zgarmaydi |
| GET | `/api/v1/quizzes/<id>/audience/` | `quiz.create` | `{restricted, total, assigned_count, students: [{id, name, username, avatar_url, assigned, can_attend, attempted}]}` |
| PUT | `/api/v1/quizzes/<id>/audience/` | `quiz.create` | `{student_ids}` |
| POST | `/api/v1/quizzes/<id>/suggest-answers/` | `quiz.create` + xizmat | AI to'g'ri javob taklifi (saqlanmaydi) |
| GET | `/api/v1/quizzes/<id>/export/?type=pdf\|docx\|xlsx\|csv\|json&mode=student\|teacher` | `quiz.create` | Fayl |
| POST | `/api/v1/quizzes/<id>/groups/<group_id>/audio/` | `quiz.create` | multipart `file`: guruh audiosi |
| DELETE | `/api/v1/quizzes/<id>/groups/<group_id>/audio/` | `quiz.create` | |
| POST | `/api/v1/quizzes/question-images/` | `quiz.create` + xizmat | multipart `file` -> `201 {id, url}` |

### Savol tuzilishi

`type`: `single, multiple, true_false, numeric, text, matching, ordering, fill_blank, essay`.

Umumiy maydonlar: `text, points` (1-100, standart 2), `order, group, image, text_after`.

| Turga xos maydonlar | |
|---|---|
| `single`, `multiple` | `options: [{text, is_correct, order}]` |
| `true_false` | `correct_bool` |
| `numeric` | `accepted_answers, tolerance` |
| `text` | `accepted_answers, case_sensitive` |
| `matching` | `pairs: [{left, right}]` |
| `ordering` | `items` |
| `fill_blank` | `blanks: [{answers}]`, matnda `{{1}}` belgilar |
| `essay` | `min_words` |

Savollar guruhi: `{id?, title, passage, transcript}`.

## Yechish (o'quvchi) va natijalar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/quizzes/<id>/start/` | `quiz.attempt` | `{started_at, ends_at, time_limit_minutes, attempts_used, attempts_left, question_count}` |
| GET | `/api/v1/quizzes/<id>/draft/` | `quiz.attempt` | Qoralama javoblar |
| PUT | `/api/v1/quizzes/<id>/draft/` | `quiz.attempt` | `{answers, elapsed_seconds}` |
| DELETE | `/api/v1/quizzes/<id>/draft/` | `quiz.attempt` | |
| POST | `/api/v1/quizzes/<id>/attempts/` | `quiz.attempt` | `{answers: [{question, selected_option \| selected_options \| value_bool \| value_text \| pairs \| order \| blanks}], duration_seconds?}` -> `201` |
| GET | `/api/v1/quizzes/<id>/attempts/?include=answers` | `quiz.view` | Urinishlar |
| GET | `/api/v1/quizzes/<id>/attempts/export/?type=xlsx\|csv` | `quiz.create` | |
| GET | `/api/v1/quizzes/<id>/not-attempted/` | `quiz.create` | Yechmaganlar |
| GET | `/api/v1/quizzes/<id>/stats/` | `quiz.view` | `[{question_id, order, label, wrong_rate, attempts_count}]` |
| POST | `/api/v1/quizzes/<id>/share-results/` | `quiz.create` | `{to, parents?}` |

## Import

Import endpointlari avval **preview** (`200`) qaytaradi; `topic` (+ `course` yoki `subject`, `title`) bilan yuborilsa qoralama test yaratadi (`201`, `warnings` bilan).

| Method | Yo'l | Kim | So'rov |
|---|---|---|---|
| POST | `/api/v1/quizzes/import/` | `quiz.create` + xizmat | multipart `file` (`.docx`, `.xlsx`) |
| POST | `/api/v1/quizzes/import-google-doc/` | `quiz.create` + xizmat | `{url}` |
| POST | `/api/v1/quizzes/import-google-form/` | `quiz.create` + xizmat | `{url}` (ochiq havola; to'g'ri javoblarsiz) |
| POST | `/api/v1/quizzes/import-text/` | `quiz.create` + xizmat | `{text}` |
| GET | `/api/v1/quizzes/template/?type=docx\|xlsx&count=` | `quiz.create` | Shablon fayl |

### Google Form'ni to'g'ri javoblar bilan import (OAuth)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/quizzes/google-forms/status/` | `quiz.create` | `{enabled}`; `false` bo'lsa tugmani yashiring |
| POST | `/api/v1/quizzes/google-forms/connect/` | `quiz.create` + xizmat | `{url, nonce}` -> `{auth_url}` |
| GET | `/api/v1/quizzes/google-forms/callback/` | hammaga | Google qaytadigan HTML sahifa (frontend chaqirmaydi) |
| GET | `/api/v1/quizzes/google-forms/result/<nonce>/` | `quiz.create` | `{status: pending \| ready \| error, preview?, error?}` |
| POST | `/api/v1/quizzes/google-forms/result/<nonce>/` | `quiz.create` + xizmat | `{topic, course \| subject, title}` -> `201` qoralama |

Oqim: tasodifiy `nonce` yarating, `connect/` dan kelgan `auth_url` ni alohida oynada oching, so'ng `result/<nonce>/` ni `pending` tugaguncha so'rab turing. `url` formaning **tahrirlash** havolasi bo'lishi kerak (`/forms/d/<id>/edit`). Natija vaqtinchalik saqlanadi (30 daqiqa).

## AI bilan test yaratish

Asinxron: ish yaratiladi (`202`), holatini so'rab turing. O'qituvchining oylik AI chegarasi tugagan bo'lsa ish xato holatiga tushadi.

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/quizzes/ai-generate/` | `quiz.create` | Oxirgi 50 ta ish |
| POST | `/api/v1/quizzes/ai-generate/` | `quiz.create` + xizmat | multipart `file` (bir nechta bo'lishi mumkin), `course \| subject, topic, title, standard, rules_text, rules_file, material_text, exam_name, question_count` (0-200), `language: uz \| uz_cyrl \| ru \| en` -> `202` |
| GET | `/api/v1/quizzes/ai-generate/<job_id>/` | `quiz.create` | Ish holati |
| POST | `/api/v1/quizzes/ai-generate/mini/` | `quiz.create` + xizmat | `{quiz_id, wrong_question_ids}` (1-30 ta) -> `202` |
| POST | `/api/v1/quizzes/ai-generate/bank/` | `quiz.create` + xizmat | `{topic, count?, course?, title?}` -> `201` |

Ish maydonlari: `id, status, topic, title, standard, language, mode (test_creator | rules | simple), question_count, course, subject, source_name, rules_name, exam_name, summary, quiz, error, warnings, created_at, updated_at`.

## O'quvchi AI (`/api/v1/ai/student/`)

Kunlik so'rov chegarasi bor (`used`, `limit`).

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/ai/student/explain/` | `quiz.attempt` | `{question, wrong_answer?, correct_answer?, language?}` -> `{explanation, tip, used, limit}` |
| POST | `/api/v1/ai/student/practice/` | `quiz.attempt` | `{topic, count?, material?, language?}` -> `{questions: [{text, options, correct_index, explanation}], used, limit}` |
