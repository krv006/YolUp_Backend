# AI bilan test yaratish

Material, qoida yoki standart asosida testni AI yaratadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/quizzes/ai-generate/` | `quiz.create` | Oxirgi 50 ta ish |
| POST | `/api/v1/quizzes/ai-generate/` | `quiz.create` + xizmat | multipart `file` (bir nechta bo'lishi mumkin), `course \| subject, topic, title, standard, rules_text, rules_file, material_text, exam_name, question_count` (0-200), `language: uz \| uz_cyrl \| ru \| en` -> `202` |
| GET | `/api/v1/quizzes/ai-generate/<job_id>/` | `quiz.create` | Ish holati |

## Ish holati

Asinxron: ish yaratiladi (`202`), holatini so'rab turing. O'qituvchining oylik AI chegarasi tugagan bo'lsa ish xato holatiga tushadi.

Ish maydonlari: `id, status, topic, title, standard, language, mode (test_creator | rules | simple), question_count, course, subject, source_name, rules_name, exam_name, summary, quiz, error, warnings, created_at, updated_at`.

**Listening audiosi biriktirilmasa:** ish baribir muvaffaqiyatli tugaydi, lekin test e'lon qilinmay **qoralama** bo'lib qoladi va o'qituvchiga `ai_quiz_ready` bildirishnomasi shu haqda matn bilan keladi. O'qituvchi audioni yuklab, keyin e'lon qiladi.

## Test yaratish xizmati

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | AI o'chirilgan; mavzu yoki material yo'q; til, savollar soni, fayl turi, soni yoki hajmi mos emas; yakunlanmagan yoki kunlik ishlar chegarasi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `permission_denied`: test yaratish xizmati yoqilmagan (`me.can_create_tests`); Guruh sizga tegishli emas |
| 404 | Ish topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
