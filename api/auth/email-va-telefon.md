# Email va telefonni tasdiqlash va almashtirish

Joriy email/telefonni kod bilan tasdiqlash va yangisiga almashtirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/me/email/request/` | kirgan | `{email, password?}`: yangi emailga kod. `password` — `email_password_required: true` bo'lsa |
| POST | `/api/v1/auth/me/email/confirm/` | kirgan | `{email, code}` |
| POST | `/api/v1/auth/me/phone/request/` | kirgan | `{phone, password}`: yangi raqamga SMS kod. `password` — joriy parol |
| POST | `/api/v1/auth/me/phone/confirm/` | kirgan | `{phone, code}` |
| POST | `/api/v1/auth/email/send-code/` | kirgan | Joriy emailni tasdiqlash kodi |
| POST | `/api/v1/auth/email/verify/` | kirgan | `{code}` -> `{verified}` |
| POST | `/api/v1/auth/phone/send-code/` | kirgan | Joriy telefonni tasdiqlash kodi |
| POST | `/api/v1/auth/phone/verify/` | kirgan | `{code}` -> `{verified}` |

## Eslatma

**Joriy parol:** `me/phone/request/` doim talab qiladi. `me/email/request/` esa akkauntda avval tasdiqlangan email bo'lgan bo'lsa talab qiladi (`GET auth/me/` dagi `email_password_required: true`); noto'g'ri yoki yuborilmasa `400`, `details.password`. `false` bo'lsa parol maydonini ko'rsatmang (2026-12-16).

**Profil orqali email o'zgarmaydi (2026-12-16):** `PATCH auth/me/` da boshqa yoki bo'sh `email` yuborilsa `400`, `details.email`. Email faqat `me/email/request/` va `me/email/confirm/` orqali o'zgaradi.

**Telefon faqat kod bilan:** `PATCH /auth/me/` dagi `phone` endi faqat o'qish uchun (yuborilsa e'tiborsiz qoldiriladi). Raqam qo'shish va almashtirish faqat `me/phone/request/` + `me/phone/confirm/` orqali.

**Parolni SMS bilan tiklash** faqat tasdiqlangan (`phone_verified: true`) raqam bo'yicha ishlaydi. Raqami tasdiqlanmagan foydalanuvchiga avval raqamni tasdiqlashni taklif qiling (`phone/send-code/` + `phone/verify/`).

Email boshqa odamning akkauntida bo'lsa ro'yxatdan o'tish, profil tahriri va email almashtirish `email` maydonida xato qaytaradi. Bitta odamning bog'langan rol-akkauntlari bir xil emailda bo'lishi mumkin.

## Xato email (2026-12-19)

Kod yuborilishidan oldin email tekshiriladi. Xato bo'lsa kod yuborilmaydi va `400`, `code: email_invalid` qaytadi: `details.email` — matn, `details.suggestion` (bo'lishi ham, bo'lmasligi ham mumkin) — taklif qilingan to'g'ri manzil. Batafsil: [changelog](../../changelog/2026-12-19-xato-email.md).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Profilda email yoki telefon kiritilmagan; allaqachon tasdiqlangan; email noto'g'ri yoki boshqa akkauntda ishlatilgan; Tasdiqlash kodi noto'g'ri yoki muddati o'tgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 429 | Juda ko'p so'rov yoki kod ([cheklovlar](../../umumiy/cheklovlar.md)) |
| 400 `sms_blocked` | Bu raqamga SMS yuborilmaydi (xizmat ko'rsatilmaydigan davlat kodi) |
| 502, 503 | SMS yoki email yuborish xizmati xatosi yoki ulanmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
