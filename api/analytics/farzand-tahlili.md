# Farzand tahlili

Ota-ona farzand bo'yicha xulosa, ball dinamikasi va reyting.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/analytics/child/<student_id>/summary/` | `link.view` | |
| GET | `/api/v1/analytics/child/<student_id>/scores/?range=8w\|6m\|all` | `link.view` | |
| GET | `/api/v1/analytics/child/<student_id>/rank/?course=&month=` | `link.view` | |
| GET | `/api/v1/analytics/children/summary/?period=week\|month` | `link.view` | Hamma farzandlar |

## Rozilik

Farzand bo'yicha endpointlarda `analytics` roziligi o'chirilgan bo'lsa `403 consent_required`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `period` noto'g'ri yoki `course` majburiy |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `consent_required`: rozilik o'chirilgan |
| 404 | O'quvchi topilmadi |

## Bog'liq hujjatlar

- [Roziliklar](../auth/roziliklar.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
