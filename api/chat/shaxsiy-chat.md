# Shaxsiy chat

O'qituvchilar ro'yxati, so'rov yuborish, chat ochish va so'rovga javob.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/chat/rooms/teachers/?child=` | `chat.use` | Yozish mumkin bo'lgan o'qituvchilar. Kuzatuvchi `child=<id>` bilan bitta farzandining o'qituvchilarini oladi |
| POST | `/api/v1/chat/rooms/direct/request/` | o'quvchi yoki ota-ona | `{teacher}` (id yoki login). Ota-ona faqat farzandining o'qituvchilariga yozadi |
| POST | `/api/v1/chat/rooms/direct/open/` | `chat.use` | `{user_id}`. O'qituvchi: istalgan o'quvchi, kuzatuvchi yoki tasdiqlangan o'qituvchi. Kuzatuvchi: tasdiqlangan farzandi va uning o'qituvchilari. O'quvchi: o'z kuzatuvchisi |
| POST | `/api/v1/chat/rooms/direct/respond/` | shu chat o'qituvchisi (ikki o'qituvchi suhbatida ikkalasi ham) | `{room_id, action: accept \| block}` |

## Real vaqtda

So'rov yuborilganda, o'qituvchi chat ochganda va so'rovga javob berganda ikkala tomonning `ws/notifications/` ulanishiga `chat_room` hodisasi keladi:

```json
{"type": "chat_room", "reason": "direct_request", "room": {"id": "...", "kind": "direct", "direct_status": "pending", "other_user": {...}}}
```

| `reason` | Qachon | Kim nima qiladi |
|---|---|---|
| `direct_request` | O'quvchi yoki ota-ona yangi so'rov yubordi (yoki bloklangan chatga qayta yubordi) | O'qituvchi ro'yxatiga xonani qo'shadi, so'rovlar sonini oshiradi |
| `direct_open` | O'qituvchi yangi chat ochdi yoki yopiq chatni ochdi | O'quvchi yoki ota-ona ro'yxatiga xonani qo'shadi |
| `direct_accept` | O'qituvchi so'rovni qabul qildi yoki kutayotgan/bloklangan chatga xabar yozdi | O'quvchi tomonda yozish maydoni ochiladi |
| `direct_block` | O'qituvchi chatni blokladi | Yozish maydoni yopiladi |

Xona ro'yxatda bo'lsa `id` bo'yicha almashtiriladi, bo'lmasa qo'shiladi. Takroriy so'rov (holat o'zgarmagan) hodisa yubormaydi.

## Bildirishnomalar

Shu hodisalar bildirishnomalar ro'yxatiga ham yoziladi (web push va mobil push bilan):

| `kind` | Kimga | Qachon |
|---|---|---|
| `chat.direct_request` | O'qituvchiga | Yangi so'rov (yoki bloklangan chatga qayta so'rov) |
| `chat.direct_open` | O'quvchi yoki ota-onaga | O'qituvchi chat ochdi |
| `chat.direct_accept` | O'quvchi yoki ota-onaga | O'qituvchi so'rovni qabul qildi |

- `link_type: "chat_room"`, `link_id` — xona id. `data`: `{room_id, reason, user_id}` (`user_id` — amalni bajargan odam).
- Bloklash uchun bildirishnoma yo'q. Takroriy so'rov va allaqachon ochiq chatni qayta qabul qilish yangi bildirishnoma yaratmaydi.
- Foydalanuvchi turini `muted_kinds` ga qo'shsa, unga bu bildirishnoma kelmaydi (chat baribir yaratiladi).

## Kim kimga yozadi

- O'qituvchi istalgan o'quvchi, kuzatuvchi va tasdiqlangan o'qituvchiga so'rovsiz yozadi. Chat darhol ochiq (`active`), ikkinchi tomon ham javob yozadi.
- Kuzatuvchi va tasdiqlangan farzandi bir-biriga so'rovsiz yozadi (2026-12-20). Bog'lanish uzilsa tarix qoladi, `can_write: false` bo'ladi. Bu chatni bloklab bo'lmaydi.
- Kuzatuvchi farzandining o'qituvchisi bilan chatni so'rovsiz ochadi. O'qituvchi bloklagan bo'lsa `403`.
- Ikki o'qituvchi orasida bitta xona bo'ladi. Birortasi bloklasa, uni faqat o'sha odam qayta ocha oladi; ikkinchisiga `403`.
- Kuzatuvchi farzandi o'qimaydigan o'qituvchiga birinchi bo'lib yoza olmaydi, lekin o'qituvchi yozsa, javob beradi.
- Har ikki tomon suhbatdoshini spam deb belgilay oladi: [shikoyat.md](shikoyat.md).
- O'qituvchi kutayotgan (`pending`) yoki o'zi bloklagan (`blocked`) shaxsiy chatga xabar yuborsa, chat ochiladi (`active`) va xabar yuboriladi. Alohida "qabul qilish" shart emas. Spam chat yopiqligicha qoladi.
- O'quvchi yoki ota-ona kutayotgan chatga yoza olmaydi (`403`), o'qituvchi javob berishini kutadi.

- Ota-onaning bog'lanishi tasdiqlanganda (yoki farzandi yangi guruhga qabul qilinganda) farzand o'qituvchilari bilan shaxsiy chat **ochiq (`active`) holda avtomatik yaratiladi** va `GET /api/v1/chat/rooms/` da ikkala tomonda ko'rinadi (xabarsiz ham). So'rov yuborish shart emas. Bloklangan yoki spam chat o'zgarmaydi. Avvalgi bog'lanishlar uchun xonalar migratsiyada yaratiladi. Bog'lanish bekor qilinsa yoki farzand guruhdan chiqsa, tarix qoladi, lekin kuzatuvchida `can_write: false`, to o'qituvchi yana o'zi yozmaguncha.

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `action` `accept` yoki `block` emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); So'rov yuborish yoki ochish huquqi yo'q; so'rov sizga tegishli emas; chat spam sifatida bloklangan; suhbatdosh o'qituvchi chatni bloklagan |
| 404 | O'qituvchi yoki foydalanuvchi topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
