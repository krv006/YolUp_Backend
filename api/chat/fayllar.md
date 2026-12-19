# Chat fayllari

Xonadagi fayl va media ro'yxati, faylni olish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/chat/rooms/<id>/attachments/?kind=file\|media` | `chat.use`, xona a'zosi | `&page=` yoki `&limit=&cursor=` -> `{count, results, next_cursor}`. `type` — `kind` ning muqobili (eski mijozlar uchun) |
| GET | `/api/v1/chat/files/<message_id>/` | `chat.use`, xona a'zosi | Xabar fayli; `?download=1` — qurilmaga saqlash |
| GET | `/api/v1/chat/attachments/<attachment_id>/?thumb=1` | `chat.use`, xona a'zosi | Biriktirma; `Range` qo'llab-quvvatlanadi. `?download=1` — qurilmaga saqlash |
| GET | `/api/v1/chat/attachments/<attachment_id>/preview/` | `chat.use`, xona a'zosi | CSV/XLSX jadval, TXT/DOCX matn (JSON): [fayl-korish.md](fayl-korish.md) |

Ro'yxatdagi har elementda `preview_url` bor: CSV, XLSX, TXT, MD, DOCX uchun ko'rish manzili, boshqa turlarda `null`. `can_download` — "Yuklab olish" tugmasini ko'rsatish mumkinmi ([yuklab-olish-ruxsati.md](yuklab-olish-ruxsati.md)).

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Chegaralar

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

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `kind` `file` yoki `media` emas; sahifa parametri noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Ruxsat yo'q |
| 403 | `download_forbidden`: guruhda yuklab olish yopiq |
| 404 | Fayl yoki xabar topilmadi |

## Bog'liq hujjatlar

- [Faylni platforma ichida ko'rish](fayl-korish.md)
- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
