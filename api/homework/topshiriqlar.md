# Topshiriq natijasi

Bitta topshiriqni va yuborilgan faylni olish; holatlar va maydonlar.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/homework/submissions/<id>/` | `homework.view` | Bitta topshiriq |
| GET | `/api/v1/homework/submissions/<id>/file/?index=` | `homework.view` | Yuborilgan fayl |

## Holatlar

`status`: `checking`, `pending_review`, `done`, `error`, `resubmit_requested`. O'quvchiga `checking` holati `pending_review` ko'rinishida keladi.

O'qituvchi tasdiqlamaguncha ball, baho, `teacher_comment` va natija o'quvchidan yashirin.

## Topshiriq maydonlari

`id, assignment_id, student_id, student_name, file_name, files [{name, size, mime, index}], comment, status, overall_score, grade, grade_value, grading, max_score, share_with_parent, teacher_comment, resubmit_comment, can_resubmit, error, is_late, created_at, checked_at`, shuningdek `result, answers` (ko'rinish huquqiga qarab).

Faqat o'qituvchiga: `can_review, reviewed_at, reviewed_by, ai_overall_score, ai_grade_value, ai_grade, ai_state (checking \| unscored \| ready \| failed \| none), ai_summary (matn yoki null), ai_checking_since, ai_result, focus`.

- `can_resubmit`: "Qayta topshirish" tugmasini faqat `true` bo'lganda yoqing — o'qituvchi qayta topshirishni so'ragan (yoki texnik xato) va bu o'quvchining eng so'nggi topshirig'i.
- Foydalanuvchiga bahoni `grade_value` (1-5) bilan ko'rsating. `overall_score` va `ai_overall_score` ichki foiz.
- `can_review`: baholash tugmasi yoqilsinmi (`pending_review` yoki `done` bo'lsa `true`).
- `ai_grade_value`: AI taklif qilgan baho (1-5). AI natijasi kelganda `grade_value` ham shu taklif bilan to'ldiriladi, o'quvchiga tasdiqlanguncha ko'rinmaydi.
- AI xulosasining to'liq tuzilmasi `ai_result.summary` da.

## `error` maydoni

Matn yoki bo'sh satr. O'qituvchi va o'quvchi javobida keladi, ota-ona javobida har doim bo'sh.

**Hali `main` ga tushmagan o'zgarish** ([CHANGELOG](../../changelog/2026-12-05-uy-vazifasi-ai-ogohlantirishlari.md), 2026-12-05): o'qituvchining vazifa fayli AI tomonidan o'qilmasa, `error` da tushuntirish matni keladi va AI natijasi bor topshiriqda ham `error` bo'sh bo'lmasligi mumkin. Uni natija bilan birga ogohlantirish sifatida ko'rsating.

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Topshiriq yoki faylni ko'rish huquqi yo'q |
| 404 | Topshiriq yoki fayl topilmadi (faqat matnli javobda fayl yo'q) |

## Bog'liq hujjatlar

- [Baholash](baholash.md)
- [AI tekshiruv](ai-tekshiruv.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
