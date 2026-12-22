# Imtihonlar

Ro'yxat, yaratish, ko'rish, o'zgartirish va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/exams/?course=&student=` | `exam.view` | Massiv (`student`: ota-ona uchun) |
| POST | `/api/v1/exams/` | `exam.manage` | `{course, template, title, starts_at \| start_now, sections: [{key, quiz, minutes?}]}` |
| GET | `/api/v1/exams/<id>/` | `exam.view` | Bo'limlari bilan |
| PATCH | `/api/v1/exams/<id>/` | `exam.manage` | `{title?, starts_at?, start_now?}` |
| DELETE | `/api/v1/exams/<id>/` | `exam.manage` | |

## Maydonlar

Ro'yxat maydonlari: `id, course, course_title, title, template_key, engine, starts_at, ends_at, total_minutes, state, server_now, has_reminder, reminder_minutes, my_total, child_result`.

Bo'lim maydonlari: `order, kind, key, group, title, minutes, manual, starts_at, ends_at, quiz` (`quiz` faqat xodimlarga).

Vaqtni hisoblashda qurilma soatiga emas, `server_now` ga tayaning.

## Bildirishnomalar (2026-12-22)

| `kind` | Qachon | Havola |
|---|---|---|
| `exam_scheduled` | Imtihon yaratildi | `exam` / imtihon id |
| `exam_rescheduled` | Boshlanish vaqti o'zgardi yoki `start_now` bilan boshlandi | `exam` / imtihon id |
| `exam_cancelled` | Kelgusi imtihon o'chirildi | yo'q (imtihon endi ochilmaydi) |

Faqat nom o'zgarsa yoki o'sha vaqt qayta yuborilsa xabar ketmaydi. Vaqt ko'chsa shaxsiy eslatma ham yangi vaqt bo'yicha ishlaydi.

## Imtihonga biriktirilgan test

Imtihon tugaguncha bunday test o'quvchi va ota-onaga ko'rinmaydi: test ro'yxatida chiqmaydi, `/api/v1/quizzes/<id>/...` `404` qaytaradi. Savollarni faqat [imtihon topshirish](topshirish.md) endpointlaridan oling. Imtihon tugagach test odatdagidek ochiladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Shablon yoki bo'lim noto'g'ri; testi biriktirilmagan, qoralama yoki savolsiz; boshlanish vaqti o'tgan; boshlangan imtihon o'zgarmaydi va o'chmaydi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruh yoki imtihon sizga tegishli emas |
| 404 | Imtihon topilmadi |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
