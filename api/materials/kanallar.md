# Kanal materiallari

Kanallarga yuborilgan fayllar "Materiallar" sahifasida alohida bo'lim bo'lib chiqadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/materials/channels/` | kirgan (a'zo bo'lgan kanallari) | `[{id, title, kind: "channel", image, is_owner, file_count}]` |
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
