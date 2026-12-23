# Davomat

Davomat yozuvlari, o'qituvchi izohi va guruh bo'yicha xulosa.

## Guruhga keyin qo'shilgan o'quvchi

O'quvchi faqat guruhga **qabul qilingandan keyin** o'tgan darslar bo'yicha hisoblanadi. Qabul qilinishidan oldingi darslar uning "kelmadi"siga yozilmaydi.

Dars ketayotganda qabul qilingan o'quvchi darsga **kirgan bo'lsa**, shu dars unga "keldi" bo'lib sanaladi; kirmagan bo'lsa dars unga umuman sanalmaydi (2026-12-23).

- `GET /courses/<id>/attendance/summary/`: har o'quvchining `attendance_percent` maxraji shu o'quvchiga tegishli darslar soni; umumiy `attendance_percent` ham shundan hisoblanadi. `lesson_count` guruhdagi barcha tugagan darslar sonini ko'rsatishda davom etadi.
- Dars kartasidagi o'quvchilar soni va davomat foizi ham shu qoida bilan: dars paytida guruhda bo'lmagan o'quvchi sanalmaydi.
- Guruhdan chiqib **qayta qo'shilgan** o'quvchi: asl birinchi qo'shilgan sana saqlanadi, shuning uchun oldingi darslari davomat tarixida qoladi. Chiqib ketgan davridagi (oxirgi yo'qlik oralig'i) darslar unga taalluqli emas va "kelmadi" bo'lmaydi. Bir necha marta chiqib qaytgan bo'lsa faqat OXIRGI yo'qlik oralig'i hisobga olinadi.
- Eski yozilganlar uchun qabul vaqti sifatida yozilish sanasi olinadi.
- Shu qoida HAMMA davomat ko'rsatkichida bir xil: o'qituvchi dashboardi va tahlili (`GET /analytics/me/`, `GET /dashboard/teacher/`), o'quvchining o'z tahlili (`lessons_attended`, `lessons_missed`, `attendance_rate_month`) va ota-ona uchun farzand tahlili (`GET /analytics/child/<id>/summary/`, `/analytics/children/summary/`). Bir o'quvchi uchun turli ekranlarda raqam farq qilmaydi.

### Xulosadagi `lesson_count` (2026-12-22)

`GET /courses/<id>/attendance/summary/` da har o'quvchi qatorida ham `lesson_count` bor: shu o'quvchiga tegishli tugagan darslar soni. "8/10 dars" kabi yozuvda maxraj sifatida shuni oling, yuqoridagi umumiy `lesson_count` ni emas.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/attendance/?lesson=&student=&course=&from=&to=` | `attendance.view` | Sahifalangan |
| GET | `/api/v1/attendance/<id>/` | `attendance.view` | |
| PATCH | `/api/v1/attendance/<id>/` | shu dars o'qituvchisi | `{teacher_note? (2000 gacha), late_reason? (200 gacha)}` |
| GET | `/api/v1/courses/<id>/attendance/summary/?range=all\|30d\|month` | `attendance.view` | |

## Dars boshlangan payt

Davomat dars birinchi marta jonli boshlangan paytdan hisoblanadi. O'qituvchi darsdan chiqib qayta kirsa hisob o'zgarmaydi. `teacher_note` 2000, `late_reason` 200 belgigacha.

## Darsga qayta kirish (2026-12-24)

Jonli darsdan chiqib qaytgan o'quvchida `left_at` yana `null` bo'ladi va `minutes` birinchi kirishdan OXIRGI chiqishgacha sanaladi (oradagi tanaffus ham kiradi). Qaytganini server ikki yo'l bilan biladi: yangi `POST /live/token/` yoki darsda yuborilayotgan [qurilma holati hisoboti](../live/qurilma-holati.md).

## Diqqat tekshiruvlari (2026-12-24)

`attention_total` faqat vaqti **kelgan** tekshiruvlarni sanaydi. Dars tugaganda vaqti kelmagan tekshiruvlar olib tashlanadi.

## Maydonlar

Maydonlar: `id, lesson, lesson_title, student, joined_at, left_at, minutes, attention_total, attention_answered, focus_exits, focus, focus_alert, focus_percent, teacher_note, late_reason`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `range` noto'g'ri; o'zgartirib bo'lmaydigan maydon yuborilgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Izohni faqat shu dars o'qituvchisi qo'shadi |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
