# Chat WebSocket

Manzil: `wss://<API_DOMENI>/ws/chat/<room_id>/?token=<access>`. Yo'nalish: ikki tomonlama. Ulanish qoidalari: [ulanish.md](ulanish.md).

## Mijozdan serverga

```json
{ "type": "message", "text": "...", "reply_to_id": "<id?>", "client_message_id": "<matn?>" }
{ "type": "typing", "kind": "text" }
{ "type": "presence", "state": "away" }
```

`presence`: tab yashirildi yoki ilova fonga o'tdi (`away`), qaytdi (`active`). Batafsil: [onlayn-holat.md](onlayn-holat.md).

`typing.kind`: `text` (standart) yoki `voice`. Fayl va ovozli xabar faqat REST orqali yuboriladi.

## Serverdan mijozga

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
| `room_updated` | `room, kind, course_id, title, description, image, allow_downloads, announcement_only, announcement_mode` | Guruh yoki kanalning rasmi, nomi, tavsifi yoki yuklab olish ruxsati o'zgardi. `announcement_*` eskirgan, doim `false` |
| `removed` | `reason?, room?` | Xonadan chiqarildingiz; `reason: "room_deleted"` bo'lsa xonaning o'zi o'chirildi. Keyin `4403` bilan yopiladi, qayta ulanmang |
| `error` | `detail` | Yuborgan xabaringiz qabul qilinmadi (yozish huquqi yo'q yoki juda tez yuborilyapti) |

Ba'zi o'zgarishlar ikki shaklda keladi (masalan `message_updated` va `message_edited`, `reaction` va `message_reaction`). Mijozda bittasini ishlating yoki takror qo'llashga chidamli qiling.

Yozish huquqi yo'q a'zoning `typing` hodisasi boshqalarga yuborilmaydi (2026-12-22). Yozish maydoni yopiq bo'lsa uni yubormang.

## Xabar tezligi (2026-12-23)

Bitta foydalanuvchi WebSocket orqali daqiqasiga 120 ta xabargacha yubora oladi. Undan ko'pi saqlanmaydi va `error` keladi: matnni maydonda saqlab qoling, biroz kutib qayta yuboring. Ulanish yopilmaydi.

## Bog'liq hujjatlar

- [Chat REST hujjatlari](../api/chat/README.md)
- [WebSocket indeksi](README.md)
