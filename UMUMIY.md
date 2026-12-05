# Umumiy shartnoma

## Bazaviy manzillar

| Prefiks | Nima uchun | Uslub |
|---|---|---|
| `/api/v1/...` | Asosiy API (web va mobil) | snake_case, URL oxirida `/` **bor** |
| `/api/v1/admin/...` | Akkaunt va chat bo'yicha admin endpointlari | snake_case, oxirida `/` bor |
| `/api/admin/v1/...` | Admin panel ([api/admin-panel.md](api/admin-panel.md)) | camelCase, oxirida `/` **yo'q** |
| `/ws/...` | WebSocket ([WEBSOCKET.md](WEBSOCKET.md)) | |

To'liq manzil: `https://<API_DOMENI>/api/v1/...`.

Holat tekshiruvi: `GET /api/health/` (hammaga). Sog'lom bo'lsa `200`, aks holda `503`.

Materiallardagi `board.pdf` yo'li ham `/` siz tugaydi ([api/boshqa.md](api/boshqa.md)).

## Autentifikatsiya (JWT)

Har bir himoyalangan so'rovda:

```
Authorization: Bearer <access>
```

- `access` token 60 daqiqa, `refresh` token 7 kun yashaydi.
- Refresh **aylanadi**: `POST /api/v1/auth/token/refresh/` javobidagi yangi `refresh` ni saqlang, eskisi bekor bo'ladi.
- Seans bekor qilinsa (chiqish, qurilmani chiqarib yuborish), shu seansning `access` tokeni ham darhol `401` qaytaradi. Bunda foydalanuvchini kirish sahifasiga qaytaring.

### Kirish

`POST /api/v1/auth/login/`

```json
{ "username": "<login yoki tasdiqlangan email>", "password": "<parol>" }
```

Javob (200):

```json
{ "access": "...", "refresh": "...", "must_change_password": false }
```

`must_change_password: true` bo'lsa foydalanuvchini parol almashtirish oynasiga yo'naltiring (`POST /api/v1/auth/password/change/`).

Ikki bosqichli himoya yoqilgan akkauntda token o'rniga:

```json
{ "two_factor_required": true, "challenge_token": "...", "expires_in": 0, "retry_after": 0, "phone_hint": "..." }
```

So'ng `POST /api/v1/auth/2fa/login/` `{challenge_token, code}` yuboriladi, javob `{access, refresh}`.

Ketma-ket ko'p xato urinishda kirish `429` qaytaradi; bu javob oddiy `{"detail": "..."}` ko'rinishida (umumiy konvertda emas).

Mobil ilova login so'rovida `X-Device-Name: <qurilma modeli>` sarlavhasini yuborsa, kirish tarixi va seanslar ro'yxatida shu nom ko'rinadi.

### Token yangilash va chiqish

| Method | Yo'l | Body | Javob |
|---|---|---|---|
| POST | `/api/v1/auth/token/refresh/` | `{refresh}` | yangi `access` va `refresh`; akkaunt o'chirilgan bo'lsa `401` |
| POST | `/api/v1/auth/logout/` | `{refresh, device_id?}` | `204`. `device_id` berilsa shu qurilmaning mobil push tokeni ham o'chiriladi |

Google va Apple orqali kirish, ro'yxatdan o'tish va boshqalar: [api/auth.md](api/auth.md).

## Xato formati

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

### Konvertdan tashqari javoblar

Bir necha joyda oddiy `{"detail": "..."}` qaytadi. Frontend ikkala shaklni ham o'qiy olsin:

- login urinishlari ko'payganda `429`;
- uy vazifasini yaratish, tahrirlash va o'chirishda o'qituvchi bo'lmagan foydalanuvchiga `403`, shuningdek vazifalar banki (`?bank=1`) uchun `403`;
- klub topilmaganda `404`.

## Cheklovlar (throttling)

So'rovlar chastotasi cheklangan: umumiy chegara va kirish, kod yuborish, qidiruv kabi sezgir endpointlar uchun alohida, qattiqroq chegaralar bor. Chegaradan oshganda:

```json
{ "success": false, "error": { "code": "throttled", "message": "...", "details": { "detail": "..." }, "retry_after": 13 } }
```

- `HTTP 429`, `error.retry_after` soniyada (yuqoriga yaxlitlangan), `Retry-After` sarlavhasi ham keladi.
- Shu muddat o'tmaguncha qayta urinmang; avtomatik qayta urinishlarni cheksiz qilmang.

## Sahifalash

Sahifalangan ro'yxatlar:

```json
{ "count": 42, "next": "https://<API_DOMENI>/api/v1/...?page=2", "previous": null, "results": [] }
```

- `?page=`, `?page_size=` (standart 20, ko'pi bilan 100).
- Qidiruv va tartiblash qo'llab-quvvatlanadigan ro'yxatlarda: `?search=`, `?ordering=` (`-` bilan teskari).
- **Hamma ro'yxat ham sahifalanmaydi**: ko'p endpointlar to'g'ridan-to'g'ri massiv yoki o'z shaklidagi obyekt qaytaradi. Modul hujjatida ko'rsatilgan.

## Til, vaqt, fayllar

- `Accept-Language: uz` (standart), `ru`, `en`. Xato matnlari va ayrim yorliqlar shu tilda keladi. Hamma matn ham tarjima qilinmagan bo'lishi mumkin.
- Sana-vaqt ISO 8601, server vaqt zonasi `Asia/Tashkent`.
- Fayl yuklash `multipart/form-data`.
- Fayllarni olish endpointlari odatda `Authorization` sarlavhasini talab qiladi: faylni so'rov bilan yuklab oling (blob). Imzolangan `?t=` parametrli havolalar (dars yozuvi, doska preview) sarlavhasiz ishlaydi, lekin muddati cheklangan: eskirsa tegishli ma'lumotni qayta so'rang.
- Brauzer so'rovlarida `X-Request-ID` sarlavhasini yuborish mumkin, javobda ham o'qiladi (muammoni qidirishda foydali).

## Ulanmagan integratsiyalar

AI, SMS, email, push, Google/Apple va tashqi xizmatlar sozlanmagan muhitda tegishli endpoint `400`, `502` yoki `503` qaytaradi, ba'zi yon amallar esa jimgina o'tkazib yuboriladi. Qolgan API ishlayveradi. Mavjudlikni bildiruvchi endpoint bo'lsa (`register/options/`, `google-forms/status/`), tugmani shunga qarab ko'rsating.

## Swagger va OpenAPI

`/api/docs/` (Swagger UI) va `/api/schema/` productionda standart holatda **yopiq** (faqat xodimlar uchun). Lokal ishlab chiqish muhitida ochiq. Shuning uchun asosiy manba shu branchdagi hujjatlar.

## Rollar va ruxsatlar

Rollar: `student`, `teacher`, `parent`, `admin`, `super_admin`. Ro'yxatdan o'tishda faqat `teacher`, `parent`, `student`.

**Tasdiqlanmagan o'qituvchida** (`me.is_approved = false`) hech qanday ruxsat yo'q.

`super_admin` barcha ruxsatlarga ega.

| Rol | Ruxsat kalitlari |
|---|---|
| `admin` | `course.view`, `course.moderate`, `lesson.view`, `lesson.cancel`, `attendance.view`, `audit.view`, `user.manage`, `notification.send`, `quiz.view`, `exam.view` |
| `teacher` | `course.create`, `course.edit`, `course.view`, `course.enroll`, `lesson.schedule`, `lesson.edit`, `lesson.cancel`, `lesson.finish`, `lesson.view`, `room.token`, `room.moderate`, `room.leave`, `voice.create`, `voice.join`, `attendance.view`, `chat.use`, `homework.assign`, `homework.view`, `notification.send_students`, `child.create`, `quiz.create`, `quiz.view`, `exam.manage`, `exam.view`, `certificate.manage`, `rating.view_own`, `stats.view_own` |
| `student` | `course.view`, `course.enroll`, `lesson.view`, `lesson.rate`, `room.token`, `room.leave`, `voice.create`, `voice.join`, `link.respond`, `attendance.view`, `chat.use`, `homework.submit`, `homework.view`, `quiz.view`, `quiz.attempt`, `exam.view`, `exam.take`, `stats.view_own` |
| `parent` | `chat.use` (faqat shaxsiy chat), `child.create`, `link.request`, `link.view`, `consent.manage`, `course.view`, `course.enroll`, `lesson.view`, `attendance.view`, `homework.view`, `quiz.view`, `exam.view` |

Ota-ona faqat bog'lanishi **tasdiqlangan** farzandining ma'lumotlarini ko'radi.
