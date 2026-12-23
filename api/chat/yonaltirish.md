# Xabarni yo'naltirish

Xabarlarni boshqa chatlarga uzatish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/chat/rooms/<id>/forward/` | `chat.use`, xona a'zosi | `{message_ids}`: shu xonaga yo'naltirish |
| POST | `/api/v1/chat/messages/forward/` | `chat.use`, xona a'zosi | `{message_ids, target_room_ids}` |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Ro'yxat bo'sh; 50 tadan ko'p xabar yoki 10 tadan ko'p chat; tizim xabari va vazifa kartasi uzatilmaydi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Chatga yozish huquqi yo'q |
| 403 | `download_forbidden`: yuklab olish yopiq guruhdagi yoki yuborgan odam yopgan (`allow_download: false`) faylni uzatib bo'lmaydi |
| 404 | Chat yoki xabar topilmadi |

## Hammasi yoki hech biri (2026-12-23)

Ro'yxatdagi bitta xabar rad etilsa (`400` yoki `403`) hech bir xabar uzatilmaydi. Avval shunday holatda oldingi xabarlar uzatilib qolishi mumkin edi. Xatodan keyin butun ro'yxatni (rad etilganini olib tashlab) qayta yuboring.

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
