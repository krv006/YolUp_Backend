# Kanal materiallari

Kanal "Materiallar" sahifasida chiqmaydi (2026-12-24). Bitta kanal fayllarini `materials/channels/<id>/` orqali olish mumkin.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/materials/channels/` | kirgan | Doim `[]` (eski mijozlar uchun qoldirilgan) |
| GET | `/api/v1/materials/channels/<channel_id>/?kind=&search=&page=` | kanal a'zosi yoki egasi | Sahifalangan: `results` va `channel {id, title, kind}` |

## Fayl maydonlari

`id, channel_id, message_id, title, name, size, kind, mime, url, source ("channel"), can_download, uploaded_by, created_at`.

- `kind`: `pdf | doc | audio | video | image | other`.
- `url`: faylning himoyalangan manzili, token bilan ochiladi.
- `can_download: false` bo'lsa "Yuklab olish" tugmasini yashiring, fayl faqat ilova ichida ko'rsatiladi ([yuklab olish ruxsati](../chat/yuklab-olish-ruxsati.md)).
- `message_id`: "Xabarga o'tish" uchun.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `kind` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Kanal a'zosi emassiz |
| 404 | Bunday kanal yo'q (guruh yoki shaxsiy chat id si berilgan bo'lsa ham) |

## Bog'liq hujjatlar

- [Kanallar](../chat/kanallar.md)
- [Material papkalari](papkalar.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
