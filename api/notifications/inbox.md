# Bildirishnomalar ro'yxati

O'z bildirishnomalari, o'qildi belgisi va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/notifications/` | kirgan | Sahifalangan: `{id, notification, is_read, read_at, created_at}` |
| DELETE | `/api/v1/notifications/<id>/` | kirgan | |
| POST | `/api/v1/notifications/<id>/read/` | kirgan | |
| POST | `/api/v1/notifications/mark-unread/` | kirgan | `{ids}` (1-500) |
| POST | `/api/v1/notifications/read-all/` | kirgan | |
| GET | `/api/v1/notifications/unread-count/` | kirgan | `{count}` |

## `notification` obyekti

`notification` maydonlari: `id, sender, description, title, body, target_type, kind, category, link_type, link_id, link {kind, id}, data, created_at`.

`category`: `assignment, submission, lesson_reminder, member_joined, mention, payment, announcement`.

Dars tugaganda o'qituvchiga `kind: "lesson.finished"` keladi; u faqat ilova ichida (push va email yo'q).

Shaxsiy chat: `chat.direct_request` (o'qituvchiga yangi so'rov), `chat.direct_open`, `chat.direct_accept` (o'quvchi yoki ota-onaga). Bosilganda `link_type: "chat_room"` bo'yicha xonani oching ([shaxsiy chat](../chat/shaxsiy-chat.md#bildirishnomalar)).

Yangi turlar (2026-12-18), ro'yxat kartasidagi `title` va `category` bilan:

| `kind` | Kimga | `title` | `category` | `link_type` / `link_id` |
|---|---|---|---|---|
| `lesson.scheduled` | guruh o'quvchilari | Yangi dars | `lesson_reminder` | `lesson` / birinchi dars id ([hujjat](../lessons/yangi-dars-hodisasi.md)) |
| `enrollment.requested` | guruh o'qituvchisi | Qo'shilish so'rovi | `member_joined` | `course` / guruh id ([hujjat](../lessons/guruhga-sorov-bildirishnomasi.md)) |
| `homework_submitted` | guruh o'qituvchisi | Vazifa topshirildi | `submission` | `assignment` / vazifa id ([hujjat](../homework/topshirish-hodisasi.md)) |

Qo'shimcha turlar (2026-12-18):

| `kind` | Kimga | `title` | `link_type` / `link_id` |
|---|---|---|---|
| `new_assignment` | guruh o'quvchilari | Yangi vazifa | `assignment` / vazifa id (avval `kind` bo'sh edi, `muted_kinds` bilan o'chirib bo'lmasdi) |
| `new_quiz` | guruh o'quvchilari | Yangi test | `quiz` / test id (kategoriya `assignment`) |
| `link.approved` | ota-ona | Bog'lanish tasdiqlandi | - (o'quvchi so'rovni tasdiqladi) |
| `enrollment.approved` | o'quvchi va uning tasdiqlangan ota-onalari | - | `course` / guruh id (ota-onaga matn bolaning ismi bilan) |
| `enrollment.removed` | o'quvchi | Guruhdan chiqarildingiz | `course` / guruh id (faqat o'qituvchi chiqarsa) |
| `lesson_cancelled` | o'quvchilar va ularning tasdiqlangan ota-onalari | - | `lesson` / dars id (ota-onaga bitta xabar, ikki bolali bo'lsa ham) |
| `homework_reviewed` | o'quvchi va (o'qituvchi "ota-onaga ko'rsatish"ni o'chirmagan bo'lsa) ota-ona | - | `submission` / topshiriq id |

`description` HTML bo'lishi mumkin.

Yangi turlar (2026-12-22):

| `kind` | Kimga | `title` | `link_type` / `link_id` |
|---|---|---|---|
| `lesson.rescheduled` | o'quvchilar va tasdiqlangan ota-onalar | Dars vaqti o'zgardi | `lesson` / dars id (kategoriya `lesson_reminder`) |
| `lesson.ending_soon` | dars o'qituvchisi | Dars tugayapti | `lesson` / dars id (kategoriya `lesson_reminder`; `data.extend_options`) |
| `exam_rescheduled` | guruh o'quvchilari | Imtihon vaqti o'zgardi | `exam` / imtihon id |
| `exam_cancelled` | guruh o'quvchilari | Imtihon bekor qilindi | - |
| `course_deleted` | a'zolar va tasdiqlangan ota-onalar | Guruh yopildi | - (`data.course_id`) |

Havolasiz bildirishnoma bosilganda sahifa ochilmaydi. Hamma tur endi o'z sarlavhasi bilan keladi: `title` ni ilovada qo'lda yozmang.

Email bildirishnoma (`notify_email`) faqat **tasdiqlangan** manzilga yuboriladi. `email_verified: false` bo'lsa sozlama yonida emailni tasdiqlash taklifini ko'rsating.

## Foydalanuvchi sozlamalari

Foydalanuvchi sozlamalari `me` orqali: `notify_messages, notify_email, notify_child_absent, notify_child_new_device, notify_homework_due, muted_kinds` ([profil](../auth/profil.md)).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `ids` 1-500 ta emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 404 | Bildirishnoma topilmadi |

## Bog'liq hujjatlar

- [Bildirishnoma turlari](bildirishnoma-turlari.md)
- [Bildirishnoma WebSocket](../../websocket/bildirishnomalar.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
