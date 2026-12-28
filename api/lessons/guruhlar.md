# Guruhlar (kurslar)

Guruh ro'yxati, yaratish, tahrirlash, o'chirish va fanlar.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/courses/` | kirgan | Sahifalangan. `?kind=` standart `group`; `club` yoki `all` |
| POST | `/api/v1/courses/` | `course.create` | Guruh yaratish |
| GET | `/api/v1/courses/<id>/` | kirgan | |
| PUT, PATCH | `/api/v1/courses/<id>/` | `course.edit` | Nom, tavsif yoki `avatar`. O'zgarsa a'zolarga [`chat_room_updated`](../../websocket/bildirishnomalar.md) keladi |
| DELETE | `/api/v1/courses/<id>/` | `course.edit` | `204`. Guruh chati va materiallari ham o'chadi, a'zolarga [`chat_room_deleted`](../../websocket/bildirishnomalar.md) keladi |
| GET | `/api/v1/courses/subjects/` | kirgan | Fanlar ro'yxati |

## Guruh maydonlari

Guruh maydonlari: `id, teacher, title, subject, subject_label, description, is_active, student_count, my_status, is_language_subject, created_at, lessons_per_week (1-14), monthly_fee, avatar (multipart), kind, payment_day (1-28), payment_reminder_days, unpaid_count, overdue_count`.

> Admin tasdig'i olib tashlangan o'qituvchi bu endpointlarni o'qiy ham olmaydi (`403`, 2026-12-22).

## Guruh o'chirilganda (2026-12-22)

A'zolar va tasdiqlangan ota-onalarga bittadan `course_deleted` xabari boradi (`data: {course_id}`, havolasiz: guruh endi ochilmaydi). Jonli darsi bo'lsa xonasi yopiladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruhni faqat egasi o'chira oladi |
| 404 | Guruh topilmadi |

## Bog'liq hujjatlar

- [Klublar](klublar.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)

## O'chirilgan guruh (2026-12-26)

O'chirilgan guruhning testlari va imtihonlari o'qituvchi ro'yxatlarida, topshirishlari "tekshiruv kutmoqda" sonlarida ko'rinmaydi.
