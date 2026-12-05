# Savol tuzilishi, rasm va audio

Savol turlari, maydonlari, savol rasmi va guruh audiosi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/quizzes/question-images/` | `quiz.create` + xizmat | multipart `file` -> `201 {id, url}` |
| POST | `/api/v1/quizzes/<id>/groups/<group_id>/audio/` | `quiz.create` | multipart `file`: guruh audiosi |
| DELETE | `/api/v1/quizzes/<id>/groups/<group_id>/audio/` | `quiz.create` | |

## Savol turlari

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

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Rasm yoki audio formati va hajmi mos emas; fayl yuborilmagan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `permission_denied`: test yaratish xizmati yoqilmagan (`me.can_create_tests`); Test yoki guruh sizga tegishli emas |
| 404 | Test yoki guruh topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
