# Chat va kanallar (`/api/v1/chat/`)

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md). Real vaqt hodisalari: [../WEBSOCKET.md](../WEBSOCKET.md).

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-onada faqat shaxsiy chat. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Xonalar

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/v1/chat/rooms/` | Sahifalangan |
| GET | `/api/v1/chat/rooms/<id>/` | |
| PATCH | `/api/v1/chat/rooms/<id>/` | Guruh o'qituvchisi: `{announcement_mode \| announcement_only}` |
| GET | `/api/v1/chat/rooms/teachers/` | Yozish mumkin bo'lgan o'qituvchilar |
| POST | `/api/v1/chat/rooms/direct/request/` | O'quvchi: `{teacher}` |
| POST | `/api/v1/chat/rooms/direct/open/` | O'qituvchi: `{user_id}` |
| POST | `/api/v1/chat/rooms/direct/respond/` | `{room_id, action: accept \| block}` |
| GET | `/api/v1/chat/rooms/<id>/members/?query=` | A'zolar (`@` bilan yozish ham ishlaydi) |
| POST | `/api/v1/chat/rooms/<id>/read/` | `{last_read_message_id}` (yoki `last_message_id`) |
| POST, DELETE | `/api/v1/chat/rooms/<id>/mute/` | POST `{until}` |
| POST, DELETE | `/api/v1/chat/rooms/<id>/pin-room/` | Xonani ro'yxat tepasiga qadash |
| DELETE | `/api/v1/chat/rooms/<id>/leave/` | Chiqish |
| POST, DELETE | `/api/v1/chat/rooms/<id>/image/` | multipart `image` |
| POST | `/api/v1/chat/rooms/<id>/report/` | `{reason: insult \| harassment \| advertising \| other, comment?}` -> `201` |
| GET | `/api/v1/chat/rooms/<id>/attachments/?kind=file\|media` | `&page=` yoki `&limit=&cursor=` -> `{count, results, next_cursor}` |

Xona maydonlari: `id, kind (course | direct | channel), course, direct_status, image, announcement_only, announcement_mode, can_write, can_comment, capabilities, description, members_count, course_ids, courses, course_kind, unpaid_count, overdue_count, title, last_message, unread, unread_count, first_unread_message_id, other_user, live_lesson, is_pinned, is_muted, pinned_message, pinned_messages, last_read_message_id, has_unread_mention, online_count, updated_at`.

## Xabarlar

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/v1/chat/rooms/<id>/messages/` | Quyidagi rejimlar |
| POST | `/api/v1/chat/rooms/<id>/messages/` | `send/` bilan bir xil, yoki `{type: "homework", assignment_id}` |
| POST | `/api/v1/chat/rooms/<id>/send/` | `text, file \| files, reply_to_id, client_message_id, mentions, message_type=voice + duration + waveform, thread_root_id` -> `201` (takroriy `client_message_id` uchun `200`) |
| POST | `/api/v1/chat/rooms/<id>/voice/` | multipart `file, duration_ms, waveform, reply_to_id, client_message_id` |
| GET | `/api/v1/chat/rooms/<id>/messages/search/?q=&limit=&cursor=` | `{total, items: [{id, message_id, cursor, text, created_at, sender_name}], next_cursor}` |
| POST | `/api/v1/chat/rooms/<id>/forward/` | `{message_ids}`: shu xonaga yo'naltirish |
| POST | `/api/v1/chat/messages/forward/` | `{message_ids, target_room_ids}` |
| POST | `/api/v1/chat/messages/bulk-delete/` | `{message_ids \| ids, scope: me \| everyone}` -> `{deleted}` |
| PATCH | `/api/v1/chat/messages/<id>/` | `{text}` |
| DELETE | `/api/v1/chat/messages/<id>/?scope=me\|everyone` | |
| POST | `/api/v1/chat/messages/<id>/reactions/` | `{emoji, toggle?}` -> `{reactions}` |
| DELETE | `/api/v1/chat/messages/<id>/reactions/?emoji=` | |
| POST, DELETE | `/api/v1/chat/rooms/<id>/pin/` | POST `{message_id}` |
| GET, POST | `/api/v1/chat/rooms/<id>/pinned/` | Qadalgan xabarlar; POST bilan qadash |
| DELETE | `/api/v1/chat/rooms/<id>/pinned/<message_id>/` | |
| GET | `/api/v1/chat/files/<message_id>/` | Xabar fayli |
| GET | `/api/v1/chat/attachments/<attachment_id>/?thumb=1` | Biriktirma; `Range` qo'llab-quvvatlanadi |

`GET messages/` rejimlari:

| Parametr | Javob |
|---|---|
| (parametrsiz) | oxirgi 100 ta, massiv |
| `?after=<ISO>` | massiv |
| `?before=&limit=` (standart 30, ko'pi bilan 100) | `{items, has_more}` |
| `?around=&limit=` | `{items, has_more_before, has_more_after}` |
| `?thread=` | post izohlari |
| `?mark_read=0` | o'qilgan deb belgilamaslik |

Xabar maydonlari: `id, room, sender, text, file_url, created_at, kind, system_key, system_params, message_type, type (text | file | image | voice | homework | system), reply_to, client_message_id, status (sent | delivered | read), edited_at, forwarded_from_name, forwarded_from, file_name, file_type, file_size, page_count, duration, waveform, attachment, attachments, reactions [{emoji, count, reacted}], assignment, my_submission, mentions, mentioned_users, thread_root, comment_count, capabilities {edit, delete, delete_everyone, pin, react, forward}`.

### Chegaralar

| Nima | Chegara |
|---|---|
| Matn | 4000 belgi |
| Bir xabardagi fayllar | 10 ta |
| Fayl hajmi | 20 MB (video 50 MB, ovoz 10 MB) |
| Ovozli xabar | 1 soniyadan 5 daqiqagacha |
| `client_message_id` | 64 belgi |
| Mention | 20 ta |
| Yo'naltirish | 50 ta xabar, 10 ta xona |
| Ommaviy o'chirish | 100 ta |
| Qadalgan xabarlar | 20 ta |
| Bitta xabardagi turli emoji | 20 ta |

## Kanallar

| Method | Yo'l | So'rov va javob |
|---|---|---|
| POST | `/api/v1/chat/channels/` | `{title, description?, course_ids?, student_ids?}` |
| PATCH, DELETE | `/api/v1/chat/channels/<id>/` | |
| POST, DELETE | `/api/v1/chat/channels/<id>/image/` | |
| GET, POST | `/api/v1/chat/channels/<id>/members/` | |
| DELETE | `/api/v1/chat/channels/<id>/members/<user_id>/` | |
| DELETE | `/api/v1/chat/channels/<id>/courses/<course_id>/` | Guruhni uzish -> `{removed}` |

Kanalga postni faqat o'qituvchi yozadi; boshqalar izoh yozishda `thread_root_id` yuboradi (`can_comment`).

Shikoyatlarni ko'rib chiqish (admin): [auth.md](auth.md) dagi `/api/v1/admin/reports/`.
