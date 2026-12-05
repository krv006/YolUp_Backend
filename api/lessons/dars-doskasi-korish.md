# Darsdan keyin doskani ko'rish

Dars doskasi sahifalari, PDF va sahifa rasmi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/<id>/board/` | kirgan | Doska sahifalari |
| GET | `/api/v1/lessons/<id>/board/pdf/` | kirgan | PDF |
| GET | `/api/v1/lessons/<id>/board/preview/<index>/?t=` | imzolangan havola | Sahifa rasmi, sarlavhasiz ochiladi |

## Eslatma

Preview havolasi imzolangan va muddatli. Eskirsa uni qaytargan so'rovni takrorlang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Havola yaroqsiz, muddati tugagan yoki boshqa darsga tegishli |
| 404 | Dars yoki sahifa topilmadi |

## Bog'liq hujjatlar

- [Dars davomidagi doska](../board/README.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
