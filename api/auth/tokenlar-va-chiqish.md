# Token yangilash va chiqish

`refresh` bilan yangi token olish va seansni yopish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/token/refresh/` | hammaga | `{refresh}` |
| POST | `/api/v1/auth/logout/` | kirgan | `{refresh?, device_id?}` -> `204` |

## Qoidalar

- `access` token 60 daqiqa, `refresh` token 7 kun yashaydi.
- Refresh **aylanadi**: javobdagi yangi `refresh` ni saqlang, eskisi bekor bo'ladi.
- `logout/` joriy so'rovning access tokenidagi seansni (`sid`) HAR DOIM yopadi: `refresh` berilmasa yoki eskirgan (yangilanishdan keyin aylantirilgan) bo'lsa ham. Shundan keyin shu access token `401` oladi.
- `logout/` da `device_id` berilsa shu qurilmaning mobil push tokeni ham o'chiriladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan; `refresh` yaroqsiz, eskirgan, bekor qilingan yoki akkaunt o'chirilgan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
