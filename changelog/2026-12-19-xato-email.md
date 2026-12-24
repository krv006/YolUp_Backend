# 2026-12-19: xato yozilgan email darhol bildiriladi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yangi xato: `email_invalid`

**Endpointlar:**

- `POST /api/v1/auth/register/email/request/`
- `POST /api/v1/auth/me/email/request/`
- `POST /api/v1/auth/email/send-code/`
- `POST /api/v1/auth/password/reset/request/` (`email` bilan)
- `POST /api/v1/auth/register/` (`email` tasdiqlanmagan holda yuborilsa)

**Nima o'zgardi:** avval `ali@gmial.com` kabi manzilga ham "kod yuborildi" javobi kelar, foydalanuvchi kelmaydigan kodni kutar edi.
Endi bunday email darhol `400` bilan qaytadi va kod yuborilmaydi.

| Holat | Misol | `suggestion` |
|---|---|---|
| Pochta nomi xato yozilgan | `ali.valiyev@gmial.com`, `ali.valiyev@gmail` | `ali.valiyev@gmail.com` |
| Yozuv shakli noto'g'ri | `ali`, `ali@` | odatda yo'q |
| Bunday Gmail manzil bo'lmaydi (nomi 6 belgidan qisqa yoki ruxsatsiz belgi bor) | `abc@gmail.com` | yo'q |
| Pochta domeni mavjud emas | `ali@yoqdomen.uz` | o'xshashi bo'lsa bor |
| Pochta serveri manzilni yuborish paytida rad etdi | | yo'q |

**So'rov/javob farqi:** so'rov va `200` javobi o'zgarmagan. Xato:

```json
{
  "success": false,
  "error": {
    "code": "email_invalid",
    "message": "Email xato yozilgan. Ehtimol, ali.valiyev@gmail.com demoqchisiz?",
    "details": { "email": ["..."], "suggestion": "ali.valiyev@gmail.com" }
  }
}
```

**Frontend nima qiladi:**

- `code === "email_invalid"` bo'lsa kod kiritish ekraniga o'tmang, `message` ni email maydoni ostida qizil rangda ko'rsating.
- `details.suggestion` bo'lsa, uni bosiladigan qilib chiqaring: bosilganda maydonga yozilsin, foydalanuvchi qayta yuborsin. O'zingiz
  avtomatik almashtirmang.
- `email/send-code/` da shu xato kelsa, foydalanuvchini emailni almashtirish oynasiga olib boring (`me/email/request/`).

## 2. Nimani aniqlab bo'lmaydi

Domeni to'g'ri, lekin qutisi yo'q manzil (masalan `ali.valiyev99887@gmail.com`) ko'pincha oldindan bilinmaydi: javob `200` bo'ladi, xat
esa bormaydi.

**Frontend nima qiladi:** kod kiritish ekranida email manzilini to'liq ko'rsating va yonida "Emailni o'zgartirish" tugmasini qo'ying.

## Tegishli hujjatlar

- [Email va telefon](../api/auth/email-va-telefon.md)
- [Ro'yxatdan o'tish](../api/auth/royxatdan-otish.md)
- [Parol](../api/auth/parol.md)
- [Xato formati](../umumiy/xato-formati.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
