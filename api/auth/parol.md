# Parolni tiklash va almashtirish

Unutilgan parolni kod orqali tiklash va kirgan holda almashtirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/password/reset/request/` | hammaga | `{phone}` yoki `{email}`. Faqat tasdiqlangan telefon yoki email bo'yicha; noma'lum yoki tasdiqlanmagan telefon `404`; yuborish xizmati ulanmagan bo'lsa `503` |
| POST | `/api/v1/auth/password/reset/verify/` | hammaga | `{phone \| email, code}` -> `{reset_token, expires_in}` |
| POST | `/api/v1/auth/password/reset/confirm/` | hammaga | `{reset_token, password}` -> `{ok}` |
| POST | `/api/v1/auth/password/change/` | kirgan | `{current_password, new_password}` -> `{password_changed_at}`. Joriy qurilmadan boshqa hamma seanslar yopiladi (ular `session_revoked` oladi) |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Kod noto'g'ri yoki muddati o'tgan; tiklash tokeni yaroqsiz; joriy parol noto'g'ri; yangi parol joriysidan farq qilishi kerak |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 404 | Telefon raqami yoki akkaunt topilmadi |
| 429 | Juda ko'p so'rov yoki kod ([cheklovlar](../../umumiy/cheklovlar.md)) |
| 503 | Yuborish xizmati ulanmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
