# Imtihon shablonlari

Bo'limlar tuzilmasi shablonlari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/exams/templates/` | `exam.view` | Shablonlar |
| POST | `/api/v1/exams/templates/` | `exam.manage` | `{name, description?, items, scoring?}` |
| DELETE | `/api/v1/exams/templates/<id>/` | `exam.manage` | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Bo'limlar ro'yxati noto'g'ri (kalit, nom, vaqt, og'irlik, tanaffus o'rni) yoki baholash sozlamasi noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Shablon topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
