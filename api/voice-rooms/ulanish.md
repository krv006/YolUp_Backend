# Ovozli xonaga kirish va chiqish

Xona tokeni olish va chiqish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/voice-rooms/<id>/join/` | guruh a'zosi | `{token, url, room, is_moderator, speak_mode, can_speak}` |
| POST | `/api/v1/voice-rooms/<id>/leave/` | `voice.join` | `{updated}` |

## Xona maydonlari

Xona maydonlari: `id, course, created_by, created_by_name, title, access_mode, speak_mode, status, scheduled_at, started_at, ended_at, participant_count, created_at, host_id, host_identity ("user-<id>")`.

`can_speak: false` bo'lsa token faqat tinglashga beriladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Xona yopilgan yoki hali boshlanmagan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruh a'zosi emassiz; kirish so'rovi tasdiqlanmagan |
| 404 | Xona topilmadi |

## Bog'liq hujjatlar

- [Kirish so'rovlari](kirish-sorovlari.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)

## Xona ichida tekshirish (2026-12-24)

Har kirishda yangi token oling. Server xonadagilarni vaqti-vaqti bilan tekshiradi: kirish huquqi qolmagan foydalanuvchi uziladi (`PARTICIPANT_REMOVED`).
