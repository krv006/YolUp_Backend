# Baholash va qayta topshirishga qaytarish

O'qituvchi bahoni tasdiqlaydi yoki qayta topshirishni so'raydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/homework/submissions/<id>/review/` | guruh o'qituvchisi | `{grade: 1-5, result?, teacher_comment?, share_with_parent?, answer_scores?}`. `grade_value` ham qabul qilinadi; eski `overall_score` (0-100) 5 ballikka o'tkaziladi. Bahosiz vazifada baho yuborilmaydi |
| POST | `/api/v1/homework/submissions/<id>/request-resubmit/` | `homework.assign` | `{comment?}`: qayta topshirishni so'rash |

## Tamoyil

AI taklif qilgan bahoni o'qituvchi tasdiqlaydi (faqat test savollaridan iborat vazifa o'zi tasdiqlanadi). Baholash faqat **5 ballik** yoki **bahosiz**.

Tasdiqlangan (`done`) natijani ham tuzatish mumkin: o'quvchiga "natija yangilandi" xabari boradi. Bahoni `grade_value` (1-5) bilan ko'rsating ([maydonlar](topshiriqlar.md)).

## Baholash tugmasi: `can_review`

O'qituvchi payload'ida `can_review` (bool) keladi. `true` bo'lsa (`pending_review` yoki `done`) "Tasdiqlash / baho qo'yish" tugmasini yoqing: AI taklif qilgan bahoni (`ai_grade_value`) `review/` ga `grade_value` sifatida yuborsangiz tasdiqlanadi. `false` bo'lsa (AI hali tekshirmoqda: `ai_state: checking`, yoki o'quvchi qayta topshirishi kutilmoqda) tugmani o'chirib, sababini ko'rsating. Tekshirilayotgan topshiriq baholanmaydi.

## Izoh uzunligi

`teacher_comment` va qayta topshirish izohi 2000 belgigacha, uzunroq bo'lsa `400`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Topshiriq baholanadigan holatda emas; baho 1-5 emas yoki kiritilmagan; `overall_score` 0-100 emas; qayta topshirishga qaytarib bo'lmaydigan holat; o'quvchi keyinroq qayta topshirgan (faqat oxirgi topshiriq qaytariladi) |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi |
| 404 | Topshiriq topilmadi |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [AI izohini tahrirlash](ai-izohni-tahrirlash.md)
- [Topshirish hodisasi](topshirish-hodisasi.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
