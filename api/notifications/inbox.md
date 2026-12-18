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

`description` HTML bo'lishi mumkin.

## Foydalanuvchi sozlamalari

Foydalanuvchi sozlamalari `me` orqali: `notify_messages, notify_email, notify_child_absent, notify_child_new_device, notify_homework_due, muted_kinds` ([profil](../auth/profil.md)).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `ids` 1-500 ta emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 404 | Bildirishnoma topilmadi |

## Bog'liq hujjatlar

- [Bildirishnoma WebSocket](../../websocket/bildirishnomalar.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
