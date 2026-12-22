# Xabar yuborish

Matn, fayl, ovozli xabar va vazifa kartasi yuborish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/chat/rooms/<id>/messages/` | `chat.use`, xona a'zosi | `send/` bilan bir xil, yoki `{type: "homework", assignment_id}` |
| POST | `/api/v1/chat/rooms/<id>/send/` | `chat.use`, xona a'zosi | `text, file \| files, reply_to_id, client_message_id, mentions, message_type=voice + duration + waveform, allow_download` (fayl uchun, [tavsifi](yuklab-olish-ruxsati.md)) -> `201` (takroriy `client_message_id` uchun `200`) |
| POST | `/api/v1/chat/rooms/<id>/voice/` | `chat.use`, xona a'zosi | multipart `file, duration_ms, waveform, reply_to_id, client_message_id` |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Izohlar

Kanal postiga izoh yozish olib tashlangan: `thread_root_id` yuborilsa `400` ([kanallar](kanallar.md)).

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

## Ruxsat etilgan fayl turlari

Tur fayl kengaytmasidan aniqlanadi (mijoz yuborgan `content_type` hisobga olinmaydi). Ro'yxatda yo'q tur
`400` bilan qaytadi: «Bu turdagi fayl yuborib bo'lmaydi (.ext)».

| Guruh | Kengaytmalar | Qanday ochiladi |
|---|---|---|
| Rasm | `.jpg .jpeg .png .gif .webp` | Brauzerda |
| Video | `.mp4 .mov .m4v` | Brauzerda |
| Audio | `.m4a .mp3 .ogg .oga .opus .webm .wav .aac` | Brauzerda |
| PDF | `.pdf` | Brauzerda |
| Office | `.doc .docx .xls .xlsx .ppt .pptx` | Yuklab olinadi; `.docx`, `.xlsx` platforma ichida ham ko'riladi |
| Matn | `.txt .csv .md` | Platforma ichida ko'riladi (`preview_url`) |
| Boshqa hujjatlar (2026-12-06) | `.rtf .odt .ods .odp` | Yuklab olinadi |
| Arxivlar (2026-12-06) | `.zip .rar .7z` | Yuklab olinadi |

Fayl tanlash oynasida `accept` ni shu ro'yxat bilan cheklang. Shunda foydalanuvchi yuborib bo'lmaydigan faylni oldindan
tanlay olmaydi.

## Xabar maydonlari

Xabar maydonlari: `id, room, sender, text, file_url, allow_download, created_at, kind, system_key, system_params, message_type, type (text | file | image | voice | homework | system), reply_to, client_message_id, status (sent | delivered | read), edited_at, forwarded_from_name, forwarded_from, file_name, file_type, file_size, page_count, duration, waveform, attachment, attachments, reactions [{emoji, count, reacted}], assignment, my_submission, mentions, mentioned_users, thread_root, comment_count, capabilities {edit, delete, delete_everyone, pin, react, forward}`.

## Vazifa kartasi (2026-12-22)

`{type: "homework"}` bilan faqat e'lon qilingan va **butun guruhga** berilgan vazifa yuboriladi, aks holda `400` (`details.assignment_id`). Kartadagi `submitted_count` hozirgi guruh a'zolari bo'yicha.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Xabar bo'sh yoki juda uzun; fayllar soni, ovoz fayli yoki davomiyligi mos emas; `client_message_id` 64 belgidan uzun; javob xabari topilmadi; mention 20 tadan ko'p; vazifa bu guruhga tegishli emas; vazifa e'lon qilinmagan yoki faqat ayrim o'quvchilarga berilgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Yozish huquqi yo'q; kanalga post faqat o'qituvchidan; shaxsiy chat hali ochiq emas; vazifa kartasini faqat guruh o'qituvchisi yuboradi |
| 404 | Chat yoki post topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
