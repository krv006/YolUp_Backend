# Uy vazifasi (`/api/v1/homework/`)

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md).

AI taklif qilgan bahoni o'qituvchi tasdiqlaydi (faqat test savollaridan iborat vazifa o'zi tasdiqlanadi). Baholash faqat **5 ballik** yoki **bahosiz**.

## Vazifalar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/homework/assignments/` | `homework.view` | Massiv. `?course=` (ixtiyoriy); o'qituvchi: `?status=draft\|active\|published`, `?bank=1`; ota-ona: `?student=` |
| POST | `/api/v1/homework/assignments/` | o'qituvchi | multipart yoki JSON (quyida) -> `201` |
| GET | `/api/v1/homework/assignments/<id>/` | `homework.view` | |
| PATCH | `/api/v1/homework/assignments/<id>/` | guruh o'qituvchisi | Yaratishdagi maydonlar + `remove_voice` |
| DELETE | `/api/v1/homework/assignments/<id>/` | guruh o'qituvchisi | |
| POST | `/api/v1/homework/assignments/<id>/assign/` | `homework.assign` | `{targets?: [{course_id, student_ids?}], course_ids?, student_ids?, due_at?, allow_late?, announce_in_chat?}` -> `201 {count, assignments}` |
| GET | `/api/v1/homework/assignments/<id>/audience/` | `homework.assign` | Vazifa kimlarga berilgan |
| PUT | `/api/v1/homework/assignments/<id>/audience/` | `homework.assign` | `{student_ids}` |
| GET | `/api/v1/homework/assignments/<id>/file/` | `homework.view` | Vazifa fayli |
| GET | `/api/v1/homework/assignments/<id>/voice/` | `homework.view` | O'qituvchining ovozli vazifasi |
| POST | `/api/v1/homework/images/` | `homework.assign` | multipart `file` (PNG/JPG/WEBP/GIF, 5 MB gacha) -> `201 {id, url}`: vazifa matni ichidagi rasm |
| GET | `/api/v1/homework/assignments/ai-stats/?period=today\|week\|month` | `homework.assign` | `{checked, pending_confirm}` |

Yaratish maydonlari: `course_id` (bo'sh bo'lsa vazifalar bankiga), `title, description, body, due_at, skill_key, lesson_id, extra_instructions, attachment, voice` (20 MB va 10 daqiqagacha), `voice_duration_ms, status (active \| draft), announce_in_chat, allow_late, ai_check, grading (five \| none), max_score, questions` (JSON, ko'pi bilan 100), `google_form_url`.

- `grading`: `five` (`max_score` = 5) yoki `none` (bahosiz). Eski `hundred` qiymati yuborilsa `five` sifatida saqlanadi.

Javob maydonlari: `id, status, published, announce_in_chat, allow_late, ai_check, grading, max_score, course_id, course_title, subject, is_bank, source_id, google_form_url, title, description, body, attachment_name, attachment_size, has_attachment, voice, due_at, skill_key, lesson_id, lesson_title, lesson_starts_at, created_at`; savollar bilan: `questions, has_questions, questions_points`.

- O'qituvchi ro'yxatida qo'shimcha: `submissions_count, students_count, submitted_count, pending_review_count, graded_count, student_ids`.
- O'quvchida: `my_submission`.
- Ota-onada: `student_id, my_submission, group_stats {average, rank, total}`.

## Topshirish (o'quvchi)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/homework/assignments/<id>/submit/` | `homework.submit` | multipart `file` yoki `files` (5 tagacha, har biri 25 MB gacha), `comment` (10000 belgigacha), `answers: [{question_id, answer}]` -> `201` |
| GET, PUT, DELETE | `/api/v1/homework/assignments/<id>/draft/` | `homework.submit` | Qoralama; PUT `{comment}` |
| GET | `/api/v1/homework/assignments/<id>/board/` | `homework.submit` | Doskada ishlash |
| PUT | `/api/v1/homework/assignments/<id>/board/` | `homework.submit` | `{sheets}` |
| POST | `/api/v1/homework/assignments/<id>/board/submit/` | `homework.submit` | `201` |
| POST | `/api/v1/homework/assignments/<id>/focus/` | `homework.submit` | `{kind: exit \| return}` |

- Topshirish chegarasi: bitta vazifaga soatiga 5 marta, jami soatiga 20 marta.
- Audio fayl faqat `speaking` ko'nikmasidagi vazifada qabul qilinadi. HEIC rasm JPEG ga o'giriladi.
- `answers[].answer`: test savolida variant indeksi (yoki indekslar massivi), ochiq savolda matn (10000 belgigacha).

## Topshiriqlar (natija va baholash)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/homework/submissions/<id>/` | `homework.view` | Bitta topshiriq |
| GET | `/api/v1/homework/submissions/<id>/file/?index=` | `homework.view` | Yuborilgan fayl |
| POST | `/api/v1/homework/submissions/<id>/recheck/` | guruh o'qituvchisi | AI qayta tekshiruvi |
| POST | `/api/v1/homework/submissions/<id>/review/` | guruh o'qituvchisi | `{grade: 1-5, result?, teacher_comment?, share_with_parent?, answer_scores?}`. `grade_value` ham qabul qilinadi; eski `overall_score` (0-100) 5 ballikka o'tkaziladi. Bahosiz vazifada baho yuborilmaydi |
| POST | `/api/v1/homework/submissions/<id>/request-resubmit/` | `homework.assign` | `{comment?}`: qayta topshirishni so'rash |
| POST | `/api/v1/homework/assignments/<id>/remind/` | `homework.assign` | `{message?, notify_parents?}` -> `{notified}` |
| POST | `/api/v1/homework/assignments/<id>/remind-child/` | `link.view` | `{student}`, soatiga 1 marta (`429`) -> `{last_reminded_at, sent}` |
| POST | `/api/v1/homework/assignments/<id>/ai-summary/` | `homework.assign` | Guruh bo'yicha AI xulosa `{summary, topics, recommendations}` |
| GET | `/api/v1/homework/report/?student_id=` | `homework.view` | Fanlar bo'yicha o'zlashtirish hisoboti. O'quvchi `student_id` siz, ota-ona farzand id bilan |

### Holatlar

`status`: `checking`, `pending_review`, `done`, `error`, `resubmit_requested`. O'quvchiga `checking` holati `pending_review` ko'rinishida keladi.

O'qituvchi tasdiqlamaguncha ball, baho, `teacher_comment` va natija o'quvchidan yashirin.

### Topshiriq maydonlari

`id, assignment_id, student_id, student_name, file_name, files [{name, size, mime, index}], comment, status, overall_score, grade, grade_value, grading, max_score, share_with_parent, teacher_comment, resubmit_comment, error, is_late, created_at, checked_at`, shuningdek `result, answers` (ko'rinish huquqiga qarab).

Faqat o'qituvchiga: `reviewed_at, reviewed_by, ai_overall_score, ai_grade_value, ai_grade, ai_state (checking \| unscored \| ready \| failed \| none), ai_summary (matn yoki null), ai_checking_since, ai_result, focus`.

- Foydalanuvchiga bahoni `grade_value` (1-5) bilan ko'rsating. `overall_score` va `ai_overall_score` ichki foiz.
- `ai_grade_value`: AI taklif qilgan baho (1-5). AI natijasi kelganda `grade_value` ham shu taklif bilan to'ldiriladi, o'quvchiga tasdiqlanguncha ko'rinmaydi.
- AI xulosasining to'liq tuzilmasi `ai_result.summary` da.

### `error` maydoni

Matn yoki bo'sh satr. O'qituvchi va o'quvchi javobida keladi, ota-ona javobida har doim bo'sh.

**Hali `main` ga tushmagan o'zgarish** ([CHANGELOG](../CHANGELOG.md), 2026-12-05): o'qituvchining vazifa fayli AI tomonidan o'qilmasa, `error` da tushuntirish matni keladi va AI natijasi bor topshiriqda ham `error` bo'sh bo'lmasligi mumkin. Uni natija bilan birga ogohlantirish sifatida ko'rsating.
