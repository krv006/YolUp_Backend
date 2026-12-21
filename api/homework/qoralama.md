# Javob qoralamasi

Topshirishdan oldin izohni saqlab turish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET, PUT, DELETE | `/api/v1/homework/assignments/<id>/draft/` | `homework.submit` | Qoralama; PUT `{comment}` |

## Qoida

Izoh 10000 belgigacha saqlanadi.

Qoralama faqat shu guruh o'quvchisiga va unga ko'rinadigan vazifada ochiladi: boshqa guruh o'quvchisiga `403`, e'lon qilinmagan vazifada `404` (2026-12-22).

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Vazifa yoki guruh topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
