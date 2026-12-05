# Farzand seanslarini boshqarish

Ota-ona farzandining ochiq seanslarini ko'radi va yopadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/children/<student_id>/sessions/` | `link.view` | Farzand seanslari |
| POST | `/api/v1/auth/children/<student_id>/sessions/logout-all/` | `link.view` | `{ended}` |
| DELETE | `/api/v1/auth/children/<student_id>/sessions/<session_id>/` | `link.view` | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); O'quvchi sizga bog'lanmagan |
| 404 | O'quvchi yoki seans topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
