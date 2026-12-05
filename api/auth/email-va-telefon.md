# Email va telefonni tasdiqlash va almashtirish

Joriy email/telefonni kod bilan tasdiqlash va yangisiga almashtirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/me/email/request/` | kirgan | `{email}`: yangi emailga kod |
| POST | `/api/v1/auth/me/email/confirm/` | kirgan | `{email, code}` |
| POST | `/api/v1/auth/me/phone/request/` | kirgan | `{phone}` |
| POST | `/api/v1/auth/me/phone/confirm/` | kirgan | `{phone, code}` |
| POST | `/api/v1/auth/email/send-code/` | kirgan | Joriy emailni tasdiqlash kodi |
| POST | `/api/v1/auth/email/verify/` | kirgan | `{code}` -> `{verified}` |
| POST | `/api/v1/auth/phone/send-code/` | kirgan | Joriy telefonni tasdiqlash kodi |
| POST | `/api/v1/auth/phone/verify/` | kirgan | `{code}` -> `{verified}` |

## Eslatma

Email boshqa odamning akkauntida bo'lsa ro'yxatdan o'tish, profil tahriri va email almashtirish `email` maydonida xato qaytaradi. Bitta odamning bog'langan rol-akkauntlari bir xil emailda bo'lishi mumkin.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Profilda email yoki telefon kiritilmagan; allaqachon tasdiqlangan; email noto'g'ri yoki boshqa akkauntda ishlatilgan; Tasdiqlash kodi noto'g'ri yoki muddati o'tgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 429 | Juda ko'p so'rov yoki kod ([cheklovlar](../../umumiy/cheklovlar.md)) |
| 502, 503 | SMS yoki email yuborish xizmati xatosi yoki ulanmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
