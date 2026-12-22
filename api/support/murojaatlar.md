# Murojaatlar

Murojaat yaratish, yozishma va yopish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/support/tickets/` | kirgan | Massiv (100 gacha). Admin: `?all=1&status=` |
| POST | `/api/v1/support/tickets/` | kirgan | `{subject, message, category?, device_info? {user_agent, language, platform, screen, url}, attachments}` -> `201` |
| GET | `/api/v1/support/tickets/<id>/` | murojaat egasi yoki admin | Ochilganda o'qilgan deb belgilanadi |
| POST | `/api/v1/support/tickets/<id>/reply/` | murojaat egasi yoki admin | `{message, attachments}` |
| POST | `/api/v1/support/tickets/<id>/close/` | murojaat egasi yoki admin | |

## Murojaat maydonlari

Murojaat maydonlari: `id, number, category, subject, status, created_at, updated_at, last_message, user, queue_position, queue_minutes, unread, rating, messages [{id, body, from_staff, author, created_at, attachments}]`.

## Biriktirma

Biriktirma: PNG, JPG, PDF; son va hajm chegarasi [`help/config/`](../help/sozlamalar.md) da. Admin javobida ovozli xabar ham bo'lishi mumkin (audio mime).

Administrator o'zi ochgan murojaatga yozsa, xabari savol hisoblanadi (`from_staff: false`), murojaat javob kutayotganlar qatorida qoladi.

Javob yozilayotganda murojaat yopilib qolsa `400` keladi ("Murojaat yopilgan."): yozishmani qayta so'rang (2026-12-22).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Mavzu yoki xabar bo'sh; mavzu 200, xabar 5000 belgidan uzun (matn qirqilmaydi); kategoriya noto'g'ri; fayl soni, turi yoki hajmi mos emas; yopilgan murojaatga javob |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Murojaatni ko'rish huquqi yo'q |
| 404 | Murojaat topilmadi |
| 429 | Juda ko'p so'rov |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
