# Mobil push (FCM)

Qurilmani ro'yxatga olish, o'chirish va sinov.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/notifications/push/device/` | kirgan | Mobil (FCM): `{token, platform: android \| ios, device_id, app_version?}` -> `201 {ok}`. Har ilova ochilganda chaqiring |
| DELETE | `/api/v1/notifications/push/device/` | kirgan | `{device_id}` -> `{removed}` |
| POST | `/api/v1/notifications/push/test/` | kirgan | O'ziga sinov bildirishnomasi |

## Push ma'lumoti

- mobil (FCM) `data`: `{notification_id, kind, link_type, link_id}`, sarlavha va matn `notification` qismida.
- chat xabari: Android `tag` va iOS `thread-id` = `chat:<xona_id>`. Shu chatni ochib turgan (faol `ws/chat/<xona_id>/` ulanishi bor) foydalanuvchiga yuborilmaydi; fonga o'tganda `{"type":"presence","state":"away"}` yuboring.

## Foydalanuvchi sozlamalari

Foydalanuvchi sozlamalari `me` orqali: `notify_messages, notify_email, notify_child_absent, notify_child_new_device, notify_homework_due, muted_kinds` ([profil](../auth/profil.md)).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Maydon xatosi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
