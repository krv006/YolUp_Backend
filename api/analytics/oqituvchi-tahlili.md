# O'qituvchi tahlili

O'qituvchi "Tahlil" bo'limi uchun uchta daraja: hamma guruhlar, bitta guruh, bitta o'quvchi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/analytics/teacher/overview/?range=` | `stats.view_own`, o'qituvchi | Hamma faol guruhlar: jami, dinamika, guruhlar solishtiruvi, e'tibor kerak va eng yaxshi o'quvchilar |
| GET | `/api/v1/analytics/teacher/courses/<id>/?range=` | `stats.view_own`, o'qituvchi | Bitta guruh: har o'quvchi, darslar, vazifalar, testlar, qiyin savollar |
| GET | `/api/v1/analytics/teacher/students/<id>/?range=&course=` | `stats.view_own`, o'qituvchi | Bitta o'quvchi, faqat shu o'qituvchining guruhlari bo'yicha. `course` berilsa faqat shu guruh |

`range`: `7d`, `30d` (standart), `90d`, `all`. Kunlar Toshkent vaqti bo'yicha, bugun ham kiradi.

## Umumiy qoidalar

- Hamma foizlar 0-100, bitta kasr xona bilan. Ma'lumot bo'lmasa `null` keladi: "0%" emas, "—" ko'rsating.
- `deltas`: xuddi shu uzunlikdagi oldingi davrga nisbatan farq (foiz punktida). `range=all` da va oldingi davr bo'sh bo'lsa `null`.
- `trends`: `{labels, attendance_rate, homework_completion, score}`, hammasi bir xil uzunlikda. Ustunlar soni: `7d` 7 ta kun,
  `30d` 6 ta (5 kunlik), `90d` 9 ta (10 kunlik), `all` oxirgi 12 oy. Bo'sh ustun `null`.

## Asosiy ko'rsatkichlar

Quyidagi maydonlar `totals`, har bir guruh va har bir o'quvchi qatorida bir xil ma'noda keladi.

| Maydon | Ma'nosi |
|---|---|
| `attendance_rate`, `lessons_attended`, `lessons_total` | Davomat. O'quvchi guruhga qo'shilishidan oldingi darslar sanalmaydi |
| `homework_completion`, `homework_submitted`, `homework_total` | Topshirilgan vazifalar. Muddati hali kelmagan vazifa sanalmaydi; muddatsiz vazifa berilgan sanasi bo'yicha kiradi |
| `homework_on_time_rate` | Topshirilganlardan muddatida topshirilgani |
| `quizzes_taken`, `quizzes_total` | Yechilgan va berilgan testlar |
| `score` | O'rtacha ball: tasdiqlangan vazifalar (eng so'nggi topshiriq) va testlar (eng so'nggi urinish) birga |
| `homework_score`, `quiz_score`, `score_count` | Shu ballning vazifa va test qismi, nechta natijadan hisoblangani |
| `grade_avg` | 5 ballik baholar o'rtachasi |

## `overview` javobi

| Maydon | Mazmuni |
|---|---|
| `range`, `from`, `to` | Davr (`all` da `from: null`) |
| `totals` | Asosiy ko'rsatkichlar + `groups_count, students_count` (takrorlanmas), `lessons_finished, lessons_cancelled, teaching_minutes, avg_rating, rating_count, pending_reviews` (hozirgi holat, davrga bog'liq emas), `avg_review_hours` (topshirilgandan tekshirilguncha), `attention_count` |
| `deltas`, `trends` | Yuqoridagi qoidalar |
| `grade_distribution` | `{"5": n, "4": n, "3": n, "2": n, "1": n}` |
| `groups[]` | `id, title, subject, kind, avatar, students_count`, asosiy ko'rsatkichlar, `deltas, lessons_finished, lessons_cancelled, teaching_minutes, avg_rating, rating_count, pending_reviews, attention_count` |
| `attention_students[]` | E'tibor kerak o'quvchilar (10 tagacha, eng muhimi birinchi): o'quvchi qatori + `course_id, course_title` |
| `top_students[]` | Eng yuqori ballilar (5 tagacha, kamida 2 ta natijasi borlar): xuddi shu shaklda |

O'quvchi ikki guruhda o'qisa, ro'yxatlarda har guruh uchun alohida qator bo'ladi. `attention_count` (jami) esa o'quvchilar soni.

## O'quvchi qatori

`id, name, username, avatar`, asosiy ko'rsatkichlar, `deltas`, `attention`, `reasons`. Guruh sahifasida `rank` ham bor
(ball bo'yicha o'rin, teng ball teng o'rin, bali yo'q bo'lsa `null`).

`attention`: `ok`, `medium` (bitta sabab), `high` (bir nechta sabab yoki ketma-ket kelmaslik).

`reasons[]`: `{code, value, message}`. `message` tayyor matn, `Accept-Language` bo'yicha tarjima qilinadi.

| `code` | Qachon | `value` |
|---|---|---|
| `absence_streak` | Oxirgi 3 ta yoki undan ko'p darsga ketma-ket kelmadi | darslar soni |
| `low_attendance` | Davomat 70% dan past (kamida 2 ta dars) | foiz |
| `missing_homework` | Vazifa bajarish 60% dan past (kamida 2 ta vazifa) | topshirilmagan vazifalar soni |
| `low_score` | O'rtacha ball 50% dan past (kamida 2 ta natija) | foiz |
| `score_drop` | Ball oldingi davrdan 15 yoki undan ko'p punktga tushdi | farq |

## `courses/<id>` javobi

`range, from, to, course {id, title, subject, kind}, totals, deltas, trends, grade_distribution` va:

| Maydon | Mazmuni |
|---|---|
| `students[]` | Guruhdagi hamma o'quvchi, `rank` bo'yicha tartiblangan |
| `lessons[]` | `{id, title, starts_at, attended, expected, attendance_rate}` |
| `assignments[]` | `{id, title, due_at, submitted, expected, completion, score, pending_reviews}` |
| `quizzes[]` | `{id, title, due_at, taken, expected, completion, score}` |
| `weak_questions[]` | Eng ko'p xato qilingan savollar (5 tagacha): `{question_id, text, quiz_id, quiz_title, answers_count, correct_rate}` |

Ro'yxatlarda yangisi birinchi, har biri 30 tagacha.

## `students/<id>` javobi

`range, from, to, student {id, name, username, avatar}, totals` (+ `focus_exits`: dars oynasidan chiqishlar),
`deltas, trends, grade_distribution` va:

| Maydon | Mazmuni |
|---|---|
| `groups[]` | `course_id, course_title`, asosiy ko'rsatkichlar, `deltas, attention, reasons, rank, students_count, joined_at, group_average {attendance_rate, homework_completion, score}` (guruh bilan solishtirish uchun) |
| `lessons[]` | `{id, course_title, title, starts_at, attended, focus_exits}` |
| `assignments[]` | `{id, course_title, title, due_at, status, on_time, score}`. `status`: topshiriq holati yoki `missing` (topshirilmagan) |
| `quizzes[]` | `{id, course_title, title, due_at, taken, score}` |

## Test nomlari

`quizzes[].title` va `weak_questions[].quiz_title` bitta guruhda takrorlanmaydi: nomsiz testda mavzu, takror nomda "Algebra (2)".

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `range` yoki `course` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | O'qituvchi emas yoki o'qituvchi hali tasdiqlanmagan |
| 404 | Guruh shu o'qituvchiniki emas; o'quvchi uning guruhlarida o'qimaydi |

## Bog'liq hujjatlar

- [O'z statistikasi](oz-statistikasi.md)
- [Davomat](../lessons/davomat.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Modul indeksi](README.md)
