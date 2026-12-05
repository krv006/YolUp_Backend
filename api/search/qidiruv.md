# Umumiy qidiruv

Guruh, dars, test, xabar va odamlar bo'yicha qidiruv.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/search/?q=&type=all\|groups\|lessons\|quizzes\|messages\|people&page=&page_size=` | kirgan | `q` kamida 2 belgi, `page_size` 50 gacha -> `{count, next, previous, results, counts}` |

## Eslatma

Odam qidiruvida boshidagi `@` e'tiborga olinmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `type` yoki son parametri noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
