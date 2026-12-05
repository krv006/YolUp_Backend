# Google va Apple orqali kirish

Provayderdan olingan `id_token` bilan kirish yoki ro'yxatdan o'tish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/social/<provider>/` | hammaga | `provider`: `google` yoki `apple`. `{id_token, role?, first_name?, last_name?}`. Javob: `200` tokenlar; `200` 2FA talabi; `201` yangi foydalanuvchi + tokenlar; `200` `{signup_required, email, first_name, last_name}` (rol tanlatib qayta yuboring) |

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Noma'lum provayder, `id_token` yo'q, yaroqsiz yoki muddati tugagan |
| 403 | Akkaunt faol emas |
| 429 | Juda ko'p so'rov yoki kod ([cheklovlar](../../umumiy/cheklovlar.md)) |
| 503 | `social_login_not_configured`: provayder ulanmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
