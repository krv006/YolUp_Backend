# Vazifani topshirish

O'quvchi fayl, matn yoki savollarga javob yuboradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/homework/assignments/<id>/submit/` | `homework.submit` | multipart `file` yoki `files` (5 tagacha, har biri 25 MB gacha), `comment` (10000 belgigacha), `answers: [{question_id, answer}]` -> `201` |

## Qoidalar

- **Vazifa bir marta topshiriladi.** Yangi topshiriq faqat o'qituvchi qayta topshirishni so'raganda (oxirgi topshiriq `resubmit_requested`) yoki oldingisi texnik xato (`error`) bilan tugaganda qabul qilinadi; aks holda 400. Topshirish tugmasini vazifadagi `can_submit` bo'yicha ko'rsating ([vazifalar](vazifalar.md)), qayta topshirish tugmasini topshiriqdagi `can_resubmit` bo'yicha ([maydonlar](topshiriqlar.md)).
- O'qituvchi qayta topshirishni so'ragan bo'lsa, muddat o'tgan bo'lsa ham qabul qilinadi (2026-12-22): `can_submit` ga qarang, `due_at` ni o'zingiz solishtirmang.
- Topshirish chegarasi: bitta vazifaga soatiga 5 marta, jami soatiga 20 marta.
- Audio fayl faqat `speaking` ko'nikmasidagi vazifada qabul qilinadi. HEIC rasm JPEG ga o'giriladi.
- `answers[].answer`: test savolida variant indeksi (yoki indekslar massivi), ochiq savolda matn (10000 belgigacha).

## Izoh uzunligi

`comment` 10 000 belgigacha. Uzunroq bo'lsa topshiriq saqlanmaydi (`400`, `details.comment`): belgilar sonini yozish paytida ko'rsating.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Vazifa allaqachon topshirilgan va o'qituvchi qayta topshirishni so'ramagan (`details.detail`); muddat tugagan; fayl ham javob ham yo'q; fayllar soni, turi yoki hajmi mos emas; audio faqat Speaking vazifasida; soatlik chegara; HEIC rasm o'qilmadi; noma'lum savol yoki variant |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruhga yozilmagansiz |
| 404 | Vazifa yoki guruh topilmadi |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Natija va maydonlar](topshiriqlar.md)
- [Qoralama](qoralama.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
