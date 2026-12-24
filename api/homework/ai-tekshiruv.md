# AI tekshiruv

AI qayta tekshiruvi, AI banneri statistikasi va guruh bo'yicha xulosa.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/homework/submissions/<id>/recheck/` | guruh o'qituvchisi | AI qayta tekshiruvi |
| GET | `/api/v1/homework/assignments/ai-stats/?period=today\|week\|month` | `homework.assign` | `{checked, pending_confirm}` |
| POST | `/api/v1/homework/assignments/<id>/ai-summary/` | `homework.assign` | Guruh bo'yicha AI xulosa `{summary, topics, recommendations}` |

## Tamoyil

AI taklif qilgan bahoni o'qituvchi tasdiqlaydi (faqat test savollaridan iborat vazifa o'zi tasdiqlanadi). Baholash faqat **5 ballik** yoki **bahosiz**.

## AI natijasi

AI tekshiruv asinxron: topshiriq `checking` holatida bo'ladi, natija keyinroq keladi. O'qituvchiga `ai_state` (`checking`, `unscored`, `ready`, `failed`, `none`), `ai_grade_value`, `ai_summary`, `ai_result` keladi ([maydonlar](topshiriqlar.md)).

Informatika kursining vazifasi umumiy tekshiruv profili bilan baholanadi.

Bir nechta rasm yoki PDF birga tekshiriladi. Bir nechta Word yoki audio fayl AI'ga yuborilmaydi va qo'lda baholanadi. Vazifa matnidagi rasmlar AI'ga berilmaydi.

## Qayta tekshiruv

**Hali `main` ga tushmagan o'zgarish** ([CHANGELOG](../../changelog/2026-12-05-uy-vazifasi-ai-ogohlantirishlari.md)): vazifaning yagona mazmuni AI o'qiy olmaydigan fayl bo'lsa, `recheck/` `400` bilan shu sababni qaytaradi.

## `ai-stats` hisobi

`checked` faqat AI natijasi bor topshiriqlarni sanaydi. AI ishlamagan yoki o'qituvchi qo'lda baholagan topshiriq kirmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | AI tekshiruv o'chirilgan; allaqachon davom etmoqda; tasdiqlangan natija qayta tekshirilmaydi; AI hozir javob bermayapti; xulosa uchun topshiriq yo'q; `period` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi |
| 404 | Vazifa yoki topshiriq topilmadi |
| 503 | `service_unavailable`: AI ulanmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
