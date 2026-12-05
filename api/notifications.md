# Bildirishnomalar (`/api/v1/notifications/`)

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md). Real vaqt: [../WEBSOCKET.md](../WEBSOCKET.md).

## Inbox

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/notifications/` | kirgan | Sahifalangan: `{id, notification, is_read, read_at, created_at}` |
| DELETE | `/api/v1/notifications/<id>/` | kirgan | |
| POST | `/api/v1/notifications/<id>/read/` | kirgan | |
| POST | `/api/v1/notifications/mark-unread/` | kirgan | `{ids}` (1-500) |
| POST | `/api/v1/notifications/read-all/` | kirgan | |
| GET | `/api/v1/notifications/unread-count/` | kirgan | `{count}` |

`notification` maydonlari: `id, sender, description, title, body, target_type, kind, category, link_type, link_id, link {kind, id}, data, created_at`.

`category`: `assignment, submission, lesson_reminder, member_joined, mention, payment, announcement`.

Dars tugaganda o'qituvchiga `kind: "lesson.finished"` keladi; u faqat ilova ichida (push va email yo'q).

`description` HTML bo'lishi mumkin.

## Yuborish

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/notifications/send/` | `notification.send` yoki `notification.send_students` | `{description, target_type, user_id?, user_ids? (500 gacha), course_id?, include_parents?, kind?, link_type?, link_id?}` |
| GET | `/api/v1/notifications/sent/` | `notification.send` | Yuborilganlar |
| GET | `/api/v1/notifications/<id>/recipients/` | `notification.send` | Qabul qiluvchilar |

`target_type`: `user, users, all, parents_of, course`.

O'qituvchi faqat o'z o'quvchilariga yuboradi; unda `link_type`/`link_id` e'tiborga olinmaydi, `kind` faqat `homework_reminder` yoki `lesson_reminder`.

## Push

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/notifications/push/vapid-key/` | kirgan | Web push: `{public_key}` |
| POST | `/api/v1/notifications/push/subscribe/` | kirgan | Web push: `{endpoint, keys: {p256dh, auth}}` |
| POST | `/api/v1/notifications/push/unsubscribe/` | kirgan | `{endpoint}` |
| POST | `/api/v1/notifications/push/device/` | kirgan | Mobil (FCM): `{token, platform: android \| ios, device_id, app_version?}` -> `201 {ok}`. Har ilova ochilganda chaqiring |
| DELETE | `/api/v1/notifications/push/device/` | kirgan | `{device_id}` -> `{removed}` |
| POST | `/api/v1/notifications/push/test/` | kirgan | O'ziga sinov bildirishnomasi |

Push ma'lumoti:

- web push JSON: `{title, body, kind, link_type, link_id}`;
- mobil (FCM) `data`: `{notification_id, kind, link_type, link_id}`, sarlavha va matn `notification` qismida.

Foydalanuvchi sozlamalari `me` orqali: `notify_messages, notify_email, notify_child_absent, notify_child_new_device, notify_homework_due, muted_kinds` ([auth.md](auth.md)).
