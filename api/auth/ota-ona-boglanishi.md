# Ota-ona va farzand bog'lanishi

So'rov yuborish, javob berish, bekor qilish, eslatish va uzish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/links/` | kirgan | Bog'lanishlar ro'yxati |
| POST | `/api/v1/auth/links/request/` | `link.request` | `{username}` yoki `{invite_code}` -> `201` yoki `200` |
| POST | `/api/v1/auth/links/<id>/respond/` | `link.respond` | O'quvchi: `{action: approve \| decline}` |
| POST | `/api/v1/auth/links/<id>/cancel/` | `link.request` | So'rovni bekor qilish |
| POST | `/api/v1/auth/links/<id>/remind/` | `link.request` | Eslatma, sutkasiga bir marta (`429`) |
| POST, DELETE | `/api/v1/auth/links/<id>/unlink/` | `link.request` | Bog'lanishni uzish |
| POST, DELETE | `/api/v1/auth/links/<id>/` | `link.request` | Yuqoridagi bilan bir xil |
| PATCH | `/api/v1/auth/links/<id>/` | `link.request`, shu kuzatuvchi | `{focus_alert_after}` (1-20) -> yangilangan bog'lanish |

## Maydonlar

Bog'lanish maydonlari: `id, parent, student, status, created_at, responded_at, grade, courses_count, last_seen_at, is_online, expires_at, reminded_at, focus_alert_after`.

- `is_online` — farzandning ochiq ulanishi bor (chat sarlavhasi bilan bir xil qoida). Keyin `ws/notifications/` dagi `presence` hodisasi bilan yangilanadi.
- `focus_alert_after` — farzand bitta darsdan necha marta chiqqanda xabar kelishi, standart `3`. Faqat kuzatuvchining o'ziga, o'quvchiga `null`. [Diqqat nazorati](../live/diqqat-nazorati.md).

## Bildirishnoma

Yangi so'rov (yoki rad etilgandan keyin qayta yuborilgan so'rov) o'quvchiga bildirishnoma sifatida keladi: `kind: "link.request"`, `link_type: "link"`, `link_id` — bog'lanish id, `data: {parent_id, link_id, name}`. Kutilayotgan so'rovni takror yuborish yangi bildirishnoma yaratmaydi (buning uchun `remind/`). O'quvchi ilovasi shu bildirishnomadan tasdiqlash oynasiga o'tkazsin.

Taklif kodi (`FK-XXXX`) har o'quvchida alohida va takrorlanmas; o'quvchi profilida (`GET /api/v1/auth/me/`, `invite_code`) keladi, ilovada o'quvchiga ko'rsating.

So'rovni bekor qilib qayta yuborish yangi bildirishnoma bermaydi: o'quvchiga xabar va eslatma birgalikda sutkasiga bir marta boradi. Bog'lanish tasdiqlanguncha farzandning `phone` va `invite_code` si `null` (2026-12-22).

## Qoida

Ota-ona faqat bog'lanishi **tasdiqlangan** farzandining ma'lumotlarini ko'radi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `focus_alert_after` 1 dan 20 gacha butun son emas; Amal so'rov holatiga mos emas (bekor qilish va eslatma faqat kutilayotgan so'rovga, uzish faqat tasdiqlanganiga) |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | O'quvchi, taklif kodi yoki so'rov topilmadi |
| 429 | Eslatma sutkasiga bir marta; o'quvchi rad etgan so'rovni 24 soat o'tmaguncha qayta yuborib bo'lmaydi (`retry_after` soniyada) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
