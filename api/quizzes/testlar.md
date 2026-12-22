# Testlar

Test ro'yxati, yaratish, ko'rish, tahrirlash, e'lon qilish va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/quizzes/` | `quiz.view` | `?course=&lesson=&subject=&status=&is_copy=&search=&ordering=created_at\|due_at\|opens_at` |
| POST | `/api/v1/quizzes/` | `quiz.create` + xizmat | `course, subject, lesson, topic` (shart), `title, description, due_at, opens_at, questions, groups, student_ids, time_limit_minutes` (1-600), `max_attempts` (1-20), `questions_per_attempt, status`. `status: draft` bo'lsa `questions` bo'sh bo'lishi mumkin |
| GET | `/api/v1/quizzes/<id>/` | `quiz.view` | O'qituvchi va admin to'liq ko'radi, boshqalar topshirish uchun variantini (`group_avg_percentage`, `is_closed` bilan) |
| PATCH | `/api/v1/quizzes/<id>/` | `quiz.create` | |
| DELETE | `/api/v1/quizzes/<id>/` | `quiz.create` | |
| POST | `/api/v1/quizzes/<id>/publish/` | `quiz.create` | E'lon qilish; kamida 1 ta savol kerak |

## Test nomi takrorlanmaydi

Bir o'qituvchida bir xil nomli test bo'lmaydi. Ko'rinadigan nom (`title`, bo'sh bo'lsa `topic`) uning boshqa testida
bor bo'lsa, test saqlanmaydi: `400`, `details.title`: "«Nom» nomli test sizda allaqachon bor. Boshqa nom qo'ying."
Nomga raqam qo'shilmaydi. Katta-kichik harf va chetdagi bo'shliq farqlanmaydi (`Kamron` va `kamron` bir xil,
`Kamron1` boshqa nom).

- Qo'lda yaratish, fayldan import (`topic` bilan), bankdan yaratish va `PATCH` bilan nom yoki mavzuni o'zgartirishda
  tekshiriladi.
- AI test: nom (yoki mavzu) so'rov paytida tekshiriladi. Fonda tayyor bo'lgan test nomi band bo'lib qolsa, test
  qoralamada qoladi va nomi o'zgartirilmaguncha e'lon qilinmaydi (`publish/` yoki `status: "published"` -> `400`).
- Guruhga berilgan nusxalar asl test nomini saqlaydi va hisobga olinmaydi.
- Boshqa o'qituvchining testlari hisobga olinmaydi.

## Nom berilmagan testlar (2026-12-22)

Mini-test, savol bankidan yaratilgan test va AI test nomsiz yaratilsa, server o'ziga nom beradi. Shu nom band bo'lsa oxiriga raqam qo'shiladi: "Kasrlar", "Kasrlar (2)". Bu yo'llarda takror nom uchun `400` kelmaydi.

Tahlil bo'limlarida ham bitta guruhdagi bir xil nomli eski testlar shu ko'rinishda ajratiladi.

## Ro'yxatdagi `is_closed`

Har bir testda `is_closed`: muddat (`due_at`) o'tgan va test endi yechilmaydi. O'quvchida muddatdan oldin boshlangan, hali tugamagan vaqtli urinish bo'lsa `false`. O'qituvchi va boshqa rollarda faqat muddatga qaraydi. Batafsil: [Testni yechish](yechish.md).

## Test yaratish xizmati

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

## Guruhga xabar va ko'rinish (2026-12-22)

- `opens_at` kelajakda bo'lsa `new_quiz` xabari yaratilganda emas, test **ochilganda** bir marta boradi. O'qituvchi testni oldinroq ochsa xabar o'sha payt ketadi.
- Imtihonga biriktirilgan test imtihon tugaguncha o'quvchi va ota-onaga ko'rinmaydi (`404`): [imtihonlar](../exams/imtihonlar.md).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Mavzu bo'sh; savol yoki to'g'ri javob yetarli emas; limitlar (vaqt 1-600, urinish 1-20) noto'g'ri; urinishlar bor testda savollar o'zgarmaydi; imtihonga biriktirilgan test o'zgartirilmaydi va o'chirilmaydi; e'lon qilingan test qoralamaga qaytmaydi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `permission_denied`: test yaratish xizmati yoqilmagan (`me.can_create_tests`); Test yoki guruh sizga tegishli emas |
| 404 | Test topilmadi |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Savol tuzilishi](savol-tuzilishi.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
