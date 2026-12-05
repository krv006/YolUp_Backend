# Imtihon topshirish

Joriy bo'lim, javoblarni saqlash, keyingi bo'lim, hodisalar va yakunlash.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/exams/<id>/current/` | `exam.take` | Joriy bo'lim |
| PUT | `/api/v1/exams/<id>/answers/` | `exam.take` | `{answers}` -> `{saved, server_now}` |
| POST | `/api/v1/exams/<id>/next-section/` | `exam.take` | Keyingi bo'limga o'tish |
| POST | `/api/v1/exams/<id>/focus/` | `exam.take` | `{kind: blur \| paste}` -> `{recorded}` |
| POST | `/api/v1/exams/<id>/finish/` | `exam.take` | `{finished_at}` |

## Vaqt

Vaqtni hisoblashda qurilma soatiga emas, `server_now` ga tayaning.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Savol imtihonga tegishli emas; o'tish mumkin bo'lgan bo'lim yo'q; hodisa turi noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Imtihon boshlanmagan yoki davom etmayapti; siz yakunlagansiz; bo'lim boshlanmagan yoki vaqti tugagan |
| 404 | Imtihon topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
