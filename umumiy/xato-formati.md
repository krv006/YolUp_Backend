# Xato formati

API xatolari bitta konvertda keladi:

```json
{
  "success": false,
  "error": {
    "code": "invalid",
    "message": "Odam o'qiydigan birinchi xabar",
    "details": { "detail": "..." }
  }
}
```

- `message` ni foydalanuvchiga ko'rsatish mumkin (tili `Accept-Language` ga bog'liq).
- `details` tuzilishi xatoga qarab o'zgaradi: maydon xatolarida `{"maydon": ["..."]}`, umumiy xatoda `{"detail": "..."}`.
- Mantiqni `message` matniga bog'lamang, HTTP status va `code` ga tayaning.

| HTTP | `code` (misollar) | Ma'nosi |
|---|---|---|
| 400 | `invalid`, `parse_error`, `two_factor_enabled` | Noto'g'ri so'rov |
| 400 | `email_invalid` | Email xato yozilgan yoki mavjud emas; `details.suggestion` (ixtiyoriy) — to'g'ri ko'rinishi |
| 401 | `not_authenticated`, `authentication_failed`, `token_not_valid` | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | `permission_denied` | Ruxsat yo'q |
| 403 | `consent_required` | Rozilik berilmagan; `details.kind` qaysi rozilik ekanini bildiradi |
| 404 | `not_found` | Topilmadi yoki sizga ko'rinmaydi |
| 405 | `method_not_allowed` | |
| 409 | `account_exists`, `conflict` | Holat ziddiyati |
| 429 | `throttled` | Juda ko'p so'rov |
| 500 | `server_error` | Ichki xato (`details: null`) |
| 502 | `sms_failed`, `email_failed` | Tashqi yuborish xizmati xatosi |
| 503 | `service_unavailable`, `sms_not_configured`, `email_not_configured`, `social_login_not_configured` | Funksiya hozir mavjud emas |

Test yaratish xizmati o'chirilgan o'qituvchi ham `403` `permission_denied` oladi. Tugmalarni oldindan yashirish uchun `GET /api/v1/auth/me/` dagi `can_create_tests` ni o'qing.

## Qo'shimcha holatlar

- Mavjud bo'lmagan `/api/...` yo'li ham `404` va shu konvertda (`code: not_found`) qaytadi, HTML emas.
- JSON tanada NUL belgisi (`\u0000`) bo'lsa hamma endpointda `400` (`code: invalid`), matn kutilgan joyda yaroqsiz belgi.

## Konvertdan tashqari javoblar

Bir necha joyda oddiy `{"detail": "..."}` qaytadi. Frontend ikkala shaklni ham o'qiy olsin:

- login urinishlari ko'payganda `429`;
- uy vazifasini yaratish, tahrirlash va o'chirishda o'qituvchi bo'lmagan foydalanuvchiga `403`, shuningdek vazifalar banki (`?bank=1`) uchun `403`;
- klub topilmaganda `404`.

## Funksiya fayllaridagi "Xatolar" jadvali

Filtr yoki so'rov parametridagi noto'g'ri id (masalan `?course=abc`) ham `400 invalid` qaytaradi (2026-12-06 gacha `500` edi).

Har bir funksiya faylida shu funksiyaga xos holatlar sanalgan. Maydon tekshiruvi xatolari (`400 invalid`) va chastota cheklovi (`429 throttled`, [cheklovlar](cheklovlar.md)) istalgan endpointda kelishi mumkin.

## Noto'g'ri turdagi qiymat (2026-12-22)

- Matn kutilgan maydonga obyekt, ro'yxat yoki `true`/`false` yuborilsa `400`, sabab shu maydon nomi ostida (`details.<maydon>`): "Matn bo'lishi kerak."
- Mavjud bo'lmagan sana (`2026-13-40`) yoki boshqa ko'rinish: `400`, "Vaqt formati noto'g'ri."
- JSON tana obyekt (`{}`) bo'lishi shart, ro'yxat yoki matn bo'lsa `400`.

## Bog'liq hujjatlar

- [Umumiy shartnoma indeksi](README.md)
