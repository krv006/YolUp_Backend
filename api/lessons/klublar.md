# Klublar (speaking club)

O'qituvchi klub ochadi va a'zolarni boshqaradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/clubs/` | `course.view` | Massiv. O'qituvchi o'z klublarini, o'quvchi a'zo bo'lganlarini, ota-ona farzandinikini ko'radi |
| POST | `/api/v1/clubs/` | o'qituvchi | `{title, description?, subject?, course_ids?, student_ids?}` |
| GET | `/api/v1/clubs/<id>/` | `course.view` | Qo'shimcha: `members_count, chat_room_id` |
| PATCH | `/api/v1/clubs/<id>/` | klub egasi | `{title?, description?}` |
| DELETE | `/api/v1/clubs/<id>/` | klub egasi | `204`. Materiallari ham o'chadi |
| GET | `/api/v1/clubs/<id>/members/` | `course.view` | A'zolar (foydalanuvchilar massivi) |
| POST | `/api/v1/clubs/<id>/members/` | klub egasi | `{course_ids?, student_ids?}` |
| DELETE | `/api/v1/clubs/<id>/members/<student_id>/` | klub egasi | |

## Eslatma

Klub guruh infratuzilmasidan foydalanadi: darslar, davomat, chat va yozuvlar shu guruh endpointlari orqali.

- Kutilayotgan so'rovi bor o'quvchini o'qituvchi qo'shsa u a'zo bo'ladi va `club_added` xabarini oladi.
- Klub o'chirilsa a'zolik va mashg'ulotlari ham jadval va hisobotlardan ketadi, a'zolarga `course_deleted` xabari boradi (2026-12-22).
- A'zo chiqarilganda [guruhdagi kabi](guruh-oquvchilari.md) ochiq ulanishlari yopiladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Nom 1-200 belgi emas; noma'lum fan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Klubni faqat o'qituvchi ochadi; klub sizniki emas |
| 404 | Klub yoki a'zo topilmadi (klub topilmaganda javob oddiy `{"detail"}` bo'lishi mumkin) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
