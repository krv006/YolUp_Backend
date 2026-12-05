# Darsga kirish oldidan kutish ekrani

Hozir darsni kutayotganlar soni.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/<id>/waiting/` | dars ishtirokchilari | `{waiting_count, total_count, students}` (`students` o'qituvchiga) |

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Jonli darsga ulanish](../live/darsga-ulanish.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
