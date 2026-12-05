# Vazifani guruh va o'quvchilarga berish

Bankdagi yoki mavjud vazifani guruhlarga tarqatish va auditoriyani boshqarish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/homework/assignments/<id>/assign/` | `homework.assign` | `{targets?: [{course_id, student_ids?}], course_ids?, student_ids?, due_at?, allow_late?, announce_in_chat?}` -> `201 {count, assignments}` |
| GET | `/api/v1/homework/assignments/<id>/audience/` | `homework.assign` | Vazifa kimlarga berilgan |
| PUT | `/api/v1/homework/assignments/<id>/audience/` | `homework.assign` | `{student_ids}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Guruh yoki o'quvchi tanlanmagan; o'quvchi guruhda emas; o'quvchi bir nechta guruhda (`course_ids` bering); bo'sh ro'yxat hammaga degani |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat o'z guruhlaringiz |
| 404 | Vazifa yoki guruh topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
