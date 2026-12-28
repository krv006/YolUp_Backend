# Kanallar

O'qituvchi kanal ochadi, a'zo va guruhlarni boshqaradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/chat/channels/` | o'qituvchi | `{title, description?, course_ids?, student_ids?}` |
| PATCH, DELETE | `/api/v1/chat/channels/<id>/` | kanal egasi | PATCH `{title?, description?}`; DELETE kanalni postlari va fayllari bilan o'chiradi |
| POST, DELETE | `/api/v1/chat/channels/<id>/image/` | kanal egasi | POST multipart `image`; DELETE rasmni olib tashlaydi. O'zgarsa a'zolarga [`chat_room_updated`](../../websocket/bildirishnomalar.md) keladi |
| GET, POST | `/api/v1/chat/channels/<id>/members/` | GET: kanal a'zosi; POST: kanal egasi | GET: a'zolar (`?query=`). POST `{course_ids?, student_ids?}` -> `{added}` |
| DELETE | `/api/v1/chat/channels/<id>/members/<user_id>/` | kanal egasi | |
| DELETE | `/api/v1/chat/channels/<id>/courses/<course_id>/` | kanal egasi | Guruhni uzish -> `{removed}` |

## Ruxsat

Hamma endpoint `chat.use` ruxsatini talab qiladi, undan tashqari xonaga a'zolik va amal huquqi tekshiriladi. Ota-ona kurs guruhlari chatini ko'rmaydi: unga shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar ochiq. Nima mumkinligini xona va xabardagi `capabilities` dan o'qing, rolga qarab taxmin qilmang.

## Bitta kanal

Bitta o'qituvchida bitta kanal bo'ladi: ikkinchisini ochish `400` (`details.detail`). Kanal o'chirilgach yana bitta ochish mumkin.

## A'zosiz kanal

Faqat `title` majburiy. `course_ids` va `student_ids` yuborilmasa yoki bo'sh ro'yxat (`[]`) bo'lsa ham kanal ochiladi (`201`,
`members_count: 1`, ya'ni faqat egasi). Egasi darhol post yozadi, a'zolarni keyin `POST /api/v1/chat/channels/<id>/members/`
bilan qo'shadi; ular avvalgi postlarni ham ko'radi.

## A'zolar

Tanlangan guruhlarning o'quvchilari va alohida tanlangan o'quvchilar bilan birga ularning tasdiqlangan ota-onalari ham qo'shiladi. Kanalga bog'langan guruhga yangi o'quvchi qo'shilsa, u avtomatik a'zo bo'ladi.

## Post

Kanalga postni faqat o'qituvchi yozadi.

**Izohlar 2026-12-22 da olib tashlandi.** Kanalda `can_comment` va `capabilities.comment` doim `false`, postlarda `comment_count` doim `0`. `thread_root_id` bilan xabar yuborilsa `400` (`details.thread_root_id`), `?thread=` bo'sh ro'yxat qaytaradi. Izoh tugmasi va sonini kanal ekranidan olib tashlang.

## Tahrirlash

`title` 1-200 belgi, `description` 2000 belgigacha. Uzunroq matn qirqilmaydi, `400` qaytadi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Kanal allaqachon bor; nom 1-200 belgi emas; tavsif 2000 belgidan uzun; identifikatorlar ro'yxati noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Kanalni faqat o'qituvchi ochadi; kanal, guruh yoki o'quvchi sizniki emas |
| 404 | A'zo yoki bog'lanish topilmadi |

## Bog'liq hujjatlar

- [Chat WebSocket](../../websocket/chat.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
