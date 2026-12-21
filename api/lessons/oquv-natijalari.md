# Guruh va o'quvchi natijalari

O'qituvchi uchun guruh bo'yicha va bitta o'quvchi bo'yicha ko'rsatkichlar.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/courses/<id>/progress/?range=&month=YYYY-MM` | `course.edit` | |
| GET | `/api/v1/courses/<id>/students/<student_id>/progress/` | `course.edit` | |

## Hisob qoidasi (2026-12-22)

- `joined_at` — o'quvchi guruhga **birinchi** qo'shilgan sana: chiqib qayta qo'shilsa ham o'zgarmaydi.
- `attendance.total` — shu o'quvchiga tegishli darslar soni; qo'shilishidan oldingi va guruhda bo'lmagan davridagi darslar kirmaydi va darslar ro'yxatida "kelmadi" bo'lib chiqmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `range` `all`, `30d`, `month` emas; `month` `YYYY-MM` ko'rinishida emas yoki ruxsat etilgan oraliqdan tashqarida |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat shu guruh o'qituvchisi |
| 404 | O'quvchi guruhda topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
