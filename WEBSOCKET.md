# WebSocket shartnomasi

Uchta kanal bor. Hamma xabar JSON, turi `type` maydonida.

| Kanal | Manzil | Yo'nalish |
|---|---|---|
| Chat | `wss://<API_DOMENI>/ws/chat/<room_id>/?token=<access>` | ikki tomonlama |
| Doska | `wss://<API_DOMENI>/ws/board/<lesson_id>/?token=<access>` | ikki tomonlama |
| Bildirishnomalar | `wss://<API_DOMENI>/ws/notifications/?token=<access>` | faqat serverdan mijozga |

## Ulanish va yopilish kodlari

| Kod | Ma'nosi | Mijoz nima qiladi |
|---|---|---|
| `4401` | Token yaroqsiz yoki seans bekor qilingan | Tokenni yangilab qayta ulaning; yangilash ham `401` bersa kirish sahifasiga |
| `4403` | A'zo emas (chat, doska) | Qayta ulanmang |

Server avval ulanishni qabul qiladi, keyin shu kod bilan yopadi: kodni `onclose` da o'qing.

Uzilib qayta ulanganda o'tkazib yuborilgan hodisalar qayta yuborilmaydi. Holatni REST orqali yangilang (chat: `messages/?after=`, doska: `GET /api/v1/board/<lesson_id>/`, bildirishnomalar: inbox).

REST orqali bajarilgan amallar ham shu kanallarga tarqatiladi.

## Chat

### Mijozdan serverga

```json
{ "type": "message", "text": "...", "reply_to_id": "<id?>", "client_message_id": "<matn?>" }
{ "type": "typing", "kind": "text" }
```

`typing.kind`: `text` (standart) yoki `voice`. Fayl va ovozli xabar faqat REST orqali yuboriladi.

### Serverdan mijozga

| `type` | Maydonlar | Qachon |
|---|---|---|
| `message` | `message` (REST dagi xabar sxemasi) | Yangi xabar |
| `typing` | `user_id, name, kind` | Kimdir yozmoqda (o'zingiznikini `user_id` bo'yicha tashlab yuboring) |
| `lesson_live` | `lesson {id, title, room_name}` | Guruhda jonli dars boshlandi; ulanish paytida dars ketayotgan bo'lsa ham keladi |
| `lesson_ended` | `lesson_id` | Jonli dars tugadi |
| `read` | `room, user_id, last_message_id, last_read_at` | Kimdir shu xabargacha o'qidi |
| `room_read` | `payload {room_id, user_id, last_read_message_id}` | O'zingizning boshqa qurilmalaringiz uchun |
| `delivered` | `room, user_id, last_message_id, last_delivered_at` | Shaxsiy chatda xabar yetib bordi |
| `message_updated` | `message` | Xabar tahrirlandi |
| `message_edited` | `payload {id, room_id, text, edited_at}` | Shu hodisaning qisqa shakli |
| `message_deleted` | `room, ids` | Xabarlar hamma uchun o'chirildi |
| `messages_removed` | `payload {room_id, message_ids, scope: everyone \| me}` | O'chirish (`me`: faqat o'zingizda) |
| `pinned` | `room, message {id, sender_name, text, message_type} \| null` | Qadalgan xabar o'zgardi |
| `room_pinned_changed` | `payload {room_id, pinned_messages}` | Qadalganlar ro'yxati |
| `reaction` | `room, message_id, emoji, user_id, added, count` | Reaksiya qo'shildi yoki olindi |
| `message_reaction` | `payload {room_id, message_id, reactions}` | Xabarning to'liq reaksiyalari |
| `room_updated` | `room, announcement_only, announcement_mode` | Xona sozlamasi o'zgardi |
| `channel_comment` | `post_id, comment_count, message` | Kanal postiga izoh |
| `removed` | | Xonadan chiqarildingiz; keyin `4403` bilan yopiladi |
| `error` | `detail` | Yuborgan xabaringiz qabul qilinmadi |

Ba'zi o'zgarishlar ikki shaklda keladi (masalan `message_updated` va `message_edited`, `reaction` va `message_reaction`). Mijozda bittasini ishlating yoki takror qo'llashga chidamli qiling.

## Doska

### Mijozdan serverga

```json
{ "type": "stroke", "sheet": 0, "stroke": { } }
{ "type": "update", "sheet": 0, "stroke_id": "...", "changes": { }, "move": [0, 0] }
```

Ruxsat va tekshiruv REST (`stroke/`) bilan bir xil.

### Serverdan mijozga

| `type` | Maydonlar |
|---|---|
| `stroke` | `sheet, stroke` |
| `stroke_updated` | `sheet, stroke` (id bo'yicha to'liq almashtiring) |
| `erase` | `sheet, stroke_ids, by, reason` |
| `sheet` | `index, title` (yangi sahifa) |
| `sheet_renamed` | `index, title` |
| `current_sheet` | `sheet` |
| `attention` | `check {id, due_at}`; faqat shu o'quvchiga ("Siz shu yerdamisiz?") |
| `focus` | `student_id, name, kind` |
| `board_granted`, `board_revoked` | `student_id` |
| `mic_request` | `student_id, name` |
| `mic_granted`, `mic_denied`, `mic_revoked`, `mic_request_cancelled` | `student_id` |
| `camera_request` | `student_id, name` |
| `camera_granted`, `camera_denied`, `camera_revoked`, `camera_request_cancelled` | `student_id` |
| `screen_revoked` | `student_id` |
| `media_mode` | `open_mic, open_camera` |
| `error` | `detail`; faqat yuboruvchiga |

## Bildirishnomalar

| `type` | Maydonlar | Izoh |
|---|---|---|
| `notification` | `notification` | Yangi bildirishnoma ([api/notifications.md](api/notifications.md) dagi sxema) |
| `chat_activity` | `room, message_id, sender_id, created_at` | Chatlar ro'yxatini yangilash uchun |
| `chat_typing` | `room, user_id, name, kind` | Ochilmagan xonada "yozmoqda"; juda katta guruhlarda yuborilmaydi |
