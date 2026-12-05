# Farzand (o'quvchi) akkaunti yaratish

Ota-ona yoki o'qituvchi o'quvchi akkauntini ochib beradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/children/` | `child.create` | Farzand (o'quvchi) akkaunti yaratish: `{username, password, first_name, last_name, parent_phone?, course_id? (o'qituvchi), grade?}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Maydon xatosi; kursga faqat o'qituvchi biriktira oladi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat o'z kursingizga o'quvchi biriktira olasiz |
| 404 | Kurs topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
