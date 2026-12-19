# Ro'yxatdan o'tish

Yangi akkaunt ochish: forma sozlamalari, telefon va email kodi, login bandligi.

## Endpointlar

Kod 5 daqiqa amal qiladi (`expires_in: 300`); tasdiqlash javobi yo'qolsa o'sha kod bilan qayta urinish mumkin: [kodni qayta tasdiqlash](kodni-qayta-tasdiqlash.md).

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/register/` | hammaga | `{username (@ belgisisiz), password, role: teacher\|parent\|student, first_name, last_name, phone, phone_token?, email?, email_token?}` -> `201` foydalanuvchi + `access`, `refresh` |
| GET | `/api/v1/auth/register/options/` | hammaga | `{email_required, email_available, phone_available}`: forma shunga qarab chiziladi |
| POST | `/api/v1/auth/register/phone/request/` | hammaga | `{phone}` -> `{sent, expires_in, retry_after}` |
| POST | `/api/v1/auth/register/phone/verify/` | hammaga | `{phone, code}` -> `{phone_token, ...}` |
| POST | `/api/v1/auth/register/email/request/` | hammaga | `{email}` -> `{sent, expires_in, retry_after}` |
| POST | `/api/v1/auth/register/email/verify/` | hammaga | `{email, code}` -> `{email_token, expires_in}` |
| GET | `/api/v1/auth/username-available/?username=` | kirgan | `{available, valid, suggestions}` |

## Qoidalar

- `username` kichik harfga o'tkazib saqlanadi: `Kamron` yuborilsa `kamron` bo'ladi. Ekranda javobdagi qiymatni ko'rsating.
- Ro'yxatdan o'tishda rol faqat `teacher`, `parent`, `student`.
- `register/phone/verify/` va `register/email/verify/` dan olingan `phone_token` / `email_token` `register/` ga yuboriladi.

Email boshqa odamning akkauntida bo'lsa ro'yxatdan o'tish, profil tahriri va email almashtirish `email` maydonida xato qaytaradi. Bitta odamning bog'langan rol-akkauntlari bir xil emailda bo'lishi mumkin.

## Xato email (2026-12-19)

Kod yuborilishidan oldin email tekshiriladi. Xato bo'lsa kod yuborilmaydi va `400`, `code: email_invalid` qaytadi: `details.email` — matn, `details.suggestion` (bo'lishi ham, bo'lmasligi ham mumkin) — taklif qilingan to'g'ri manzil. Batafsil: [changelog](../../changelog/2026-12-19-xato-email.md).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Rol ruxsat etilmagan; email boshqa akkauntda ishlatilgan; email tasdiqlanishi shart bo'lsa-yu tasdiqlanmagan; `phone_token` yoki `email_token` noto'g'ri yoki muddati o'tgan; Tasdiqlash kodi noto'g'ri yoki muddati o'tgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 429 | Juda ko'p so'rov yoki kod ([cheklovlar](../../umumiy/cheklovlar.md)) |
| 502, 503 | SMS yoki email yuborish xizmati xatosi yoki ulanmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
