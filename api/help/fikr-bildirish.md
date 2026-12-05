# Maqolaga fikr bildirish

Maqola foydali bo'ldimi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/help/feedback/` | kirgan | `{article, helpful, reason?, comment?, language?}` -> `201` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Maqola kaliti, `helpful` yoki `reason` noto'g'ri; izoh 500 belgidan uzun |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
