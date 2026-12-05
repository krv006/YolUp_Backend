# Murojaat biriktirmalari

Himoyalangan faylni olish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/support/attachments/<id>/` | murojaat egasi yoki admin | Himoyalangan fayl |

## Biriktirma

Biriktirma: PNG, JPG, PDF; son va hajm chegarasi [`help/config/`](../help/sozlamalar.md) da. Admin javobida ovozli xabar ham bo'lishi mumkin (audio mime).

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Ko'rish huquqi yo'q |
| 404 | Fayl topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
