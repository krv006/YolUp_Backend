# Vazifalar

Vazifa ro'yxati, yaratish, ko'rish, tahrirlash va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/homework/assignments/` | `homework.view` | Massiv. `?course=` (ixtiyoriy); o'qituvchi: `?status=draft\|active\|published`, `?bank=1`; ota-ona: `?student=` |
| POST | `/api/v1/homework/assignments/` | o'qituvchi | multipart yoki JSON (quyida) -> `201` |
| GET | `/api/v1/homework/assignments/<id>/` | `homework.view` | |
| PATCH | `/api/v1/homework/assignments/<id>/` | guruh o'qituvchisi | Yaratishdagi maydonlar + `remove_voice` |
| DELETE | `/api/v1/homework/assignments/<id>/` | guruh o'qituvchisi | |

## Yaratish maydonlari

Yaratish maydonlari: `course_id` (bo'sh bo'lsa vazifalar bankiga), `title, description, body, due_at, skill_key, lesson_id, extra_instructions, attachment, voice` (20 MB va 10 daqiqagacha), `voice_duration_ms, status (active \| draft), announce_in_chat, allow_late, ai_check, grading (five \| none), max_score, questions` (JSON, ko'pi bilan 100), `google_form_url`.

`due_at` o'tgan bo'lsa `status=active` bilan yaratish, qoralamani e'lon qilish va `assign/` `400` qaytaradi (`details.due_at`), 1 daqiqagacha farq o'tadi (2026-12-25). Qoralama o'tgan muddat bilan saqlanadi.

- `grading`: `five` (`max_score` = 5) yoki `none` (bahosiz). Eski `hundred` qiymati yuborilsa `five` sifatida saqlanadi.

## Javob maydonlari

Javob maydonlari: `id, status, published, announce_in_chat, allow_late, ai_check, grading, max_score, course_id, course_title, subject, is_bank, source_id, google_form_url, title, description, body, attachment_name, attachment_size, has_attachment, voice, due_at, skill_key, lesson_id, lesson_title, lesson_starts_at, created_at`; savollar bilan: `questions, has_questions, questions_points`.

- O'qituvchi ro'yxatida qo'shimcha: `submissions_count, students_count, submitted_count, pending_review_count, graded_count, student_ids`.
- O'quvchida: `my_submission`, `can_submit` (ro'yxatda ham, bitta vazifada ham). `can_submit=false` bo'lsa topshirish tugmasini ko'rsatmang: vazifa topshirilgan va o'qituvchi qayta topshirishni so'ramagan.
- Vazifa faqat ba'zi o'quvchilarga berilgan bo'lsa, boshqalarga (va ularning ota-onasiga) u hech qayerda ko'rinmaydi: ro'yxat, dars kartasidagi `assignment`, hisobot va sonlar. Bitta vazifa so'rovi `404` (2026-12-20).
- "Muddati yaqin" uchun alohida endpoint yo'q: son ham, ro'yxat ham shu massivdan bir xil shart bilan olinadi (`can_submit` va `due_at` kelajakda).
- Ota-onada: `student_id, my_submission, group_stats {average, rank, total}`.

## Baholash tamoyili

AI taklif qilgan bahoni o'qituvchi tasdiqlaydi (faqat test savollaridan iborat vazifa o'zi tasdiqlanadi). Baholash faqat **5 ballik** yoki **bahosiz**.

## Sonlar qoidasi (2026-12-22)

`submitted_count` va `graded_count` faqat vazifa berilgan **hozirgi** o'quvchilarni sanaydi, har biri bir marta: guruhdan chiqqan o'quvchi kirmaydi, son `students_count` dan oshmaydi. O'rtacha ball har o'quvchining **oxirgi** topshirig'idan olinadi.

Muddat o'zgarsa muddat eslatmalari yangi vaqt bo'yicha qaytadan yuboriladi. Qayta topshirishi kutilayotgan o'quvchi ham "topshirmagan" hisoblanadi va eslatma oladi.

## Hisob qoidalari

- `pending_review_count` faqat vazifa berilgan o'quvchilarning topshiriqlarini sanaydi: guruhdan chiqqan yoki ro'yxatdan olib tashlangan o'quvchi kirmaydi.
- O'rtacha ball (`avg_score`) faqat o'qituvchi tasdiqlagan baholardan hisoblanadi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Nom bo'sh; muddat, ko'nikma, holat yoki `grading` noto'g'ri; fayl turi yoki hajmi mos emas; ovoz chegaradan katta; topshiriqlar bor bo'lsa savollar yoki baholash turi o'zgarmaydi; e'lon qilingan vazifa qoralamaga qaytmaydi; darsga faqat tugagan dars bog'lanadi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi (o'qituvchi bo'lmaganga javob oddiy `{"detail"}`); vazifani ko'rish huquqi yo'q |
| 404 | Vazifa yoki guruh topilmadi |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Fayl, ovoz va rasm](vazifa-fayllari.md)
- [Guruhlarga berish](guruhlarga-berish.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
