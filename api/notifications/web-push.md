# Web push

Brauzer push obunasi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/notifications/push/vapid-key/` | kirgan | Web push: `{public_key}` |
| POST | `/api/v1/notifications/push/subscribe/` | kirgan | Web push: `{endpoint, keys: {p256dh, auth}}` |
| POST | `/api/v1/notifications/push/unsubscribe/` | kirgan | `{endpoint}` |

## Push ma'lumoti

- web push JSON: `{title, body, kind, link_type, link_id}`.

## Foydalanuvchi sozlamalari

Foydalanuvchi sozlamalari `me` orqali: `notify_messages, notify_email, notify_child_absent, notify_child_new_device, notify_homework_due, muted_kinds` ([profil](../auth/profil.md)).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Maydon xatosi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |

## `endpoint` talabi (2026-12-23)

`endpoint` brauzer bergan ochiq internetdagi `https` manzili bo'lishi kerak. Boshqa manzil `400` qaytaradi ("Push manzili noto'g'ri."). Brauzer bergan qiymatni o'zgartirmay yuboring.

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
