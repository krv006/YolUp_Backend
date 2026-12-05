# Faol seanslar

Ochiq seanslar ro'yxati va ularni yopish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/sessions/` | kirgan | `[{id, device, ip, city, last_active, is_current}]` |
| DELETE | `/api/v1/auth/sessions/<id>/` | kirgan | Seansni yopish |
| POST | `/api/v1/auth/sessions/logout-others/` | kirgan | `{revoked}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Joriy seans aniqlanmadi (qayta kiring) |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 404 | Seans topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
