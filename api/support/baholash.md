# Murojaatni baholash

Yopilgan murojaatga egasi baho qo'yadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/support/tickets/<id>/rate/` | murojaat egasi | `{stars: 1-5, tags, comment}` (izoh 500 belgigacha) |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Murojaat yopilmagan yoki allaqachon baholangan; `stars` 1-5 emas; teg qiymati noto'g'ri; izoh 500 belgidan uzun |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Faqat murojaat egasi |
| 404 | Murojaat topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
