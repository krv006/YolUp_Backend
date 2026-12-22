# Imtihon natijalari

Guruh va o'quvchi natijalari, PDF va guruhga ulashish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/exams/<id>/results/` | `exam.view` | |
| GET | `/api/v1/exams/<id>/results/<student_id>/` | `exam.view` | |
| GET | `/api/v1/exams/<id>/results/<student_id>/pdf/` | `exam.view` | PDF |
| POST | `/api/v1/exams/<id>/share-results/` | `exam.manage` | `{to: "group_chat"}` |

## Guruh o'rtachasi

O'rtacha faqat hozir guruhda bo'lgan o'quvchilar natijasidan hisoblanadi, natijalar ro'yxati bilan bir xil tarkib.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Natijalar imtihon tugagach ko'rinadi va ulashiladi; `to` hozircha faqat `group_chat` |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Imtihon sizga tegishli emas |
| 404 | Imtihon yoki qatnashchi topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
