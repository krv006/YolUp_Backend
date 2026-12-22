# Xabarlarni o'qish va qidirish

Xabarlar tarixi, xona ichida qidiruv va o'qildi belgisi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/chat/rooms/<id>/messages/` | `chat.use`, xona a'zosi | Quyidagi rejimlar |
| GET | `/api/v1/chat/rooms/<id>/messages/search/?q=&limit=&cursor=` | `chat.use`, xona a'zosi | `{total, items: [{id, message_id, cursor, text, created_at, sender_name}], next_cursor}` |
| POST | `/api/v1/chat/rooms/<id>/read/` | `chat.use`, xona a'zosi | `{last_read_message_id}` (yoki `last_message_id`) |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## `GET messages/` rejimlari

| Parametr | Javob |
|---|---|
| (parametrsiz) | oxirgi 100 ta, massiv |
| `?after=<ISO>` | massiv |
| `?before=&limit=` (standart 30, ko'pi bilan 100) | `{items, has_more}` |
| `?around=&limit=` | `{items, has_more_before, has_more_after}` |
| `?thread=` | eskirgan: kanal izohlari olib tashlangan, bo'sh ro'yxat |
| `?mark_read=0` | o'qilgan deb belgilamaslik |

## Xabar maydonlari

Xabar maydonlari: `id, room, sender, text, file_url, allow_download, created_at, kind, system_key, system_params, message_type, type (text | file | image | voice | homework | system), reply_to, client_message_id, status (sent | delivered | read), edited_at, forwarded_from_name, forwarded_from, file_name, file_type, file_size, page_count, duration, waveform, attachment, attachments, reactions [{emoji, count, reacted}], assignment, my_submission, mentions, mentioned_users, thread_root, comment_count, capabilities {edit, delete, delete_everyone, pin, react, forward}`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Qidiruv so'zi yo'q; son parametri noto'g'ri; xabar yoki post bu chatda yo'q |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Bu chatga kirish huquqi yo'q |
| 404 | Chat topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
