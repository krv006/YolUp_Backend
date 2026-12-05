# Chat ustidan shikoyat

Shaxsiy suhbatni shikoyat bilan belgilash.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/chat/rooms/<id>/report/` | `chat.use`, xona a'zosi | `{reason: insult \| harassment \| advertising \| other, comment?}` -> `201` |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Faqat shaxsiy suhbat; `reason` qiymati noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Bu chatga kirish huquqi yo'q |
| 404 | Chat topilmadi |

## Bog'liq hujjatlar

- [Admin: shikoyatlar](admin-shikoyatlar.md)
- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
