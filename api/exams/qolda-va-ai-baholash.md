# Writing AI baholash va qo'lda ball qo'yish

O'qituvchi AI tahlilini so'raydi yoki ball kiritadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/exams/<id>/results/<student_id>/writing-ai/` | `exam.manage` | Writing bo'limini AI baholashga yuborish |
| PUT | `/api/v1/exams/<id>/results/<student_id>/manual/` | `exam.manage` | `{scores: {...}, comment?}` |

## Bir vaqtda baholash

Writing va Speaking ballari ikki oynadan bir vaqtda saqlansa ham ikkalasi qoladi. `comment` 2000 belgigacha.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | AI Writing faqat IELTS imtihonida; AI sozlanmagan; Writing javobi yo'q; bo'limni qo'lda baholab bo'lmaydi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Imtihon sizga tegishli emas |
| 404 | O'quvchi topilmadi yoki qatnashmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
