# Chat xonalari

Xonalar ro'yxati, xona ma'lumoti, a'zolar, chiqish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/chat/rooms/` | `chat.use` | Sahifalangan |
| GET | `/api/v1/chat/rooms/<id>/` | `chat.use`, xona a'zosi | |
| GET | `/api/v1/chat/rooms/<id>/members/?query=` | `chat.use`, xona a'zosi | A'zolar (`@` bilan yozish ham ishlaydi) |
| DELETE | `/api/v1/chat/rooms/<id>/leave/` | `chat.use`, xona a'zosi | `204`. Chat faqat o'z ro'yxatidan yashiriladi, yangi xabar kelsa qaytadi. Guruh, klub yoki kanalni o'chirmaydi |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Xona maydonlari

Xona maydonlari: `id, kind (course | direct | channel), course, direct_status, image, announcement_only, announcement_mode, can_write, can_comment, allow_downloads, capabilities, description, members_count, course_ids, courses, course_kind, unpaid_count, overdue_count, title, last_message, unread, unread_count, first_unread_message_id, other_user, live_lesson, is_pinned, is_muted, pinned_message, pinned_messages, last_read_message_id, has_unread_mention, online_count, updated_at`.

`allow_downloads` — a'zolar fayllarni qurilmasiga saqlay oladimi. `capabilities.download` — shu foydalanuvchi uchun natija, `capabilities.manage_downloads` — sozlamani o'zgartira oladimi: [yuklab-olish-ruxsati.md](yuklab-olish-ruxsati.md).

`other_user.children` faqat o'qituvchi ota-ona bilan shaxsiy chatni ochganda keladi: shu ota-onaning o'qituvchi guruhlarida o'qiydigan farzandlari, `[{id, name}]`. Chat sarlavhasida "Ota-ona: Ali, Vali" kabi ko'rsating. Boshqa hollarda bo'sh ro'yxat.

`can_comment` kanalda doim `false`: izohlar olib tashlangan ([kanallar](kanallar.md)).

`announcement_only`, `announcement_mode` va `capabilities.announcement` eskirgan: doim `false`. Yozish mumkinligini `can_write` dan oling.

`members_count` kanal va kurs guruhida keladi (o'qituvchi + a'zolar), shaxsiy chatda `null`. `online_count` shu ro'yxatdan hisoblanadi, shuning uchun `online_count <= members_count`.

## Yashirish va butunlay o'chirish (2026-12-29)

`capabilities.delete_room` `true` bo'lsa foydalanuvchi egasi va xonani butunlay o'chira oladi. Avval tasdiq so'rang: ma'lumot qaytarilmaydi.

| Xona | So'rov |
|---|---|
| `kind: course`, `course_kind: group` | `DELETE /api/v1/courses/<course>/` ([guruhlar](../lessons/guruhlar.md)) |
| `kind: course`, `course_kind: club` | `DELETE /api/v1/clubs/<course>/` ([klublar](../lessons/klublar.md)) |
| `kind: channel` | `DELETE /api/v1/chat/channels/<id>/` ([kanallar](kanallar.md)) |

Qolganlarda (`delete_room: false`, shaxsiy chat) faqat `leave/` bor: tugmani "Ro'yxatdan yashirish" deb nomlang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Bu chatga kirish huquqi yo'q |
| 404 | Chat topilmadi |

## Bog'liq hujjatlar

- [Xona sozlamalari](xona-sozlamalari.md)
- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
