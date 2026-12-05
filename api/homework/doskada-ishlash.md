# Vazifani doskada bajarish

O'quvchi javobni doska sahifalarida yozib topshiradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/homework/assignments/<id>/board/` | `homework.submit` | Doskada ishlash |
| PUT | `/api/v1/homework/assignments/<id>/board/` | `homework.submit` | `{sheets}` |
| POST | `/api/v1/homework/assignments/<id>/board/submit/` | `homework.submit` | `201` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Vazifa yoki guruh topilmadi |

## Bog'liq hujjatlar

- [Topshirish](topshirish.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
