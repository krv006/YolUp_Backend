# Ovozli xonaga taklif qilish

Xona egasi yoki guruh o'qituvchisi guruh a'zolarini xonaga taklif qiladi. Taklif qilingan odam kirish so'rovini yubormaydi va kutmaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/voice-rooms/<id>/invitable/?q=` | xona egasi yoki guruh o'qituvchisi | Taklif qilish mumkin bo'lgan guruh a'zolari, `q` ism yoki login bo'yicha qidiradi: `[{id, name, username, avatar, request_status, is_inside}]` |
| POST | `/api/v1/voice-rooms/<id>/invite/` | xona egasi yoki guruh o'qituvchisi | `{user_ids: [...]}` -> `{invited: [id, ...]}` |

## Maydonlar

- `request_status`: `null` (so'rov va taklif yo'q), `pending` (so'rov yuborgan, javob kutmoqda), `approved` (kira oladi), `denied` (rad etilgan).
- `is_inside`: hozir xonada.

## Xulq

- Taklif qilinganda `request_status` `approved` bo'ladi: `pending` so'rov ham shu bilan tasdiqlanadi, oldin rad etilgan odam qayta kira oladi.
- Taklif qilingan odamga `voice.invited` bildirishnomasi boradi ([turlar](../notifications/bildirishnoma-turlari.md)). Xonaning ichida turgan odamga xabar bormaydi.
- Taklif oynasini `invite_only` xonada ham, ochiq xonada ham ko'rsatish mumkin.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `user_ids` ro'yxat emas yoki bo'sh; guruhda bo'lmagan odam bor; xona yopilgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Xona egasi yoki guruh o'qituvchisi emassiz |
| 404 | Xona topilmadi |

## Bog'liq hujjatlar

- [Kirish so'rovlari](kirish-sorovlari.md)
- [Xonalar](xonalar.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
