# Roziliklar

Ota-ona farzand bo'yicha roziliklarni boshqaradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/consents/` | `consent.manage` | Roziliklar |
| POST | `/api/v1/auth/consents/` | `consent.manage` | `{student, kind, granted}` |

## Ta'siri

Rozilik o'chirilgan bo'lsa tegishli ma'lumot so'ralganda `403 consent_required` qaytadi, `details.kind` qaysi rozilik ekanini bildiradi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); O'quvchi sizga bog'lanmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
