# Jadval

Darslar va guruhga berilgan testlar bitta jadvalda.

`results[]` dagi darsda `number` (tartib raqami) ham bor: [dars raqami](dars-raqami-va-holat-belgilari.md).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/schedule/?from=&to=` | kirgan | `from` va `to` shart, oraliq 100 kundan oshmaydi; `?course=`, `?student=` (ota-ona). Javob `{from, to, count, results}`, `results[].type`: `lesson` yoki `quiz` |

> Admin tasdig'i olib tashlangan o'qituvchi bu endpointlarni o'qiy ham olmaydi (`403`, 2026-12-22).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `from` va `to` yo'q; `to` `from` dan oldin; oraliq 100 kundan katta |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
