# Jonli dars, ovozli xonalar, doska

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md). Real vaqt hodisalari: [../WEBSOCKET.md](../WEBSOCKET.md).

Video aloqa LiveKit orqali: backend token va server manzilini beradi, mijoz LiveKit SDK bilan ulanadi.

## Jonli dars (`/api/v1/live/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/token/` | `room.token` | `{lesson_id}` -> `{token, url, room, is_teacher, join_delay_ms, open_mic, open_camera}` |
| POST | `/api/v1/live/leave/` | `room.leave` | `{lesson_id}` -> `{updated}` |
| GET | `/api/v1/live/attention/?lesson_id=` | `room.token` | `{check: {id, due_at} \| null}` |
| POST | `/api/v1/live/attention/` | `room.token` | `{check_id}` -> `{answered_at}` |
| POST | `/api/v1/live/focus/` | `room.token` | `{lesson_id, kind: exit \| return}`. `exit` javobida `exit_count, threshold, parent_notified` |
| POST | `/api/v1/live/request-mic/` | `room.token` | `{lesson_id}` |
| POST | `/api/v1/live/request-camera/` | `room.token` | `{lesson_id}` |
| DELETE | `/api/v1/live/lesson/<lesson_id>/mic-request/` | `room.token` | O'z so'rovini bekor qilish, `204` |
| DELETE | `/api/v1/live/lesson/<lesson_id>/camera-request/` | `room.token` | `204` |
| POST | `/api/v1/live/release-media/` | `room.token` | `{lesson_id, kind: microphone \| camera \| screen}` -> `{revoked, open}` |
| GET | `/api/v1/live/lesson/<lesson_id>/media-mode/` | `room.token` | `open_mic`, `open_camera` |
| PATCH | `/api/v1/live/lesson/<lesson_id>/media-mode/` | `room.moderate` | `{open_mic?, open_camera?}` |
| GET | `/api/v1/live/lesson/<lesson_id>/presence/` | `room.token` | `{count, avatars}` |
| POST | `/api/v1/live/lesson/<lesson_id>/client-health/` | `room.token` | Qurilma holati hisoboti (quyida) -> `201 {id}` |
| GET | `/api/v1/live/lesson/<lesson_id>/signals/` | `room.moderate` | `{away_students, pending_mic_requests, pending_camera_requests}` |
| POST | `/api/v1/live/grant-mic/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/deny-mic/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/grant-camera/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/deny-camera/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/allow-share/` | `room.moderate` | `{lesson_id, identity}`: ekran ulashishga ruxsat |
| POST | `/api/v1/live/mute-all/` | `room.moderate` | `{lesson_id, kind?: audio \| video, except?}` -> `{muted}` yoki `{camera_off}` |
| POST | `/api/v1/live/camera-off-all/` | `room.moderate` | `{lesson_id}` |
| POST | `/api/v1/live/invite/` | `room.moderate` | `{lesson_id, student_id?}` -> `{invited}` |
| POST | `/api/v1/live/ban/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/unban/` | `room.moderate` | `{lesson_id, student_id}` |

- O'quvchi darsga faqat o'qituvchi boshlagandan keyin kira oladi.
- `join_delay_ms > 0` bo'lsa ulanishdan oldin shuncha kuting va foydalanuvchiga "Navbatda" holatini ko'rsating.

`client-health` maydonlari (hammasi ixtiyoriy): `cpu_constrained, hardware_concurrency, device_memory, connection_quality, page_visible, events, tracks: [{source, fps, width, height, target_bitrate, bitrate, quality_limitation_reason, packets_lost, jitter, rtt}]`.

## Ovozli xonalar (`/api/v1/voice-rooms/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/voice-rooms/?course=` | `voice.join` | Ro'yxat |
| POST | `/api/v1/voice-rooms/` | `voice.create` | `{course, title, access_mode, scheduled_at? (kelajakda)}` |
| GET | `/api/v1/voice-rooms/<id>/` | `voice.join` | |
| POST | `/api/v1/voice-rooms/<id>/join/` | guruh a'zosi | `{token, url, room, is_moderator}` |
| POST | `/api/v1/voice-rooms/<id>/leave/` | `voice.join` | `{updated}` |
| POST | `/api/v1/voice-rooms/<id>/close/` | xona egasi yoki guruh o'qituvchisi | |
| GET | `/api/v1/voice-rooms/<id>/raise-hand/` | xona egasi yoki guruh o'qituvchisi | Qo'l ko'targanlar |
| POST | `/api/v1/voice-rooms/<id>/raise-hand/` | `voice.join` | `201` |
| DELETE | `/api/v1/voice-rooms/<id>/raise-hand/` | `voice.join` | `204` |
| POST | `/api/v1/voice-rooms/<id>/raise-hand/<user_id>/allow/` | xona egasi yoki guruh o'qituvchisi | |
| POST | `/api/v1/voice-rooms/<id>/raise-hand/<user_id>/dismiss/` | xona egasi yoki guruh o'qituvchisi | |
| POST | `/api/v1/voice-rooms/<id>/request-join/` | `voice.join` | `201`: kirish so'rovi |
| GET | `/api/v1/voice-rooms/<id>/requests/` | xona egasi yoki guruh o'qituvchisi | |
| POST | `/api/v1/voice-rooms/<id>/requests/<request_id>/approve/` | xona egasi yoki guruh o'qituvchisi | |
| POST | `/api/v1/voice-rooms/<id>/requests/<request_id>/deny/` | xona egasi yoki guruh o'qituvchisi | |

Xona maydonlari: `id, course, created_by, created_by_name, title, access_mode, status, scheduled_at, started_at, ended_at, participant_count, created_at, host_id, host_identity ("user-<id>")`.

## Doska (`/api/v1/board/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/board/<lesson_id>/` | `room.token` | Doskaning joriy holati |
| POST | `/api/v1/board/<lesson_id>/stroke/` | `room.token` (chizish huquqi) | `{sheet, stroke}` -> `201` |
| PATCH | `/api/v1/board/<lesson_id>/stroke/<stroke_id>/` | `room.token` (chizish huquqi) | `{sheet, changes?, move?}` |
| POST | `/api/v1/board/<lesson_id>/erase/` | `room.token` (chizish huquqi) | `{sheet, stroke_ids, reason?}` -> `{removed}` |
| POST | `/api/v1/board/<lesson_id>/sheet/` | `room.moderate` | `{title}` -> `201 {index, title}` |
| PATCH | `/api/v1/board/<lesson_id>/sheet/<index>/` | `room.moderate` | `{title}` |
| POST | `/api/v1/board/<lesson_id>/current-sheet/` | dars o'qituvchisi | `{sheet}`: joriy sahifa |
| POST | `/api/v1/board/<lesson_id>/grant/` | `room.moderate` | `{student_id}` yoki `{student_ids}` yoki `{mode: all \| none}` |
| POST | `/api/v1/board/<lesson_id>/revoke/` | `room.moderate` | `{student_id}` |
| POST | `/api/v1/board/<lesson_id>/send-to-chat/` | `room.moderate` | `201 {message_id}` |
| POST | `/api/v1/board/<lesson_id>/solve/` | `room.token` | `{expr}`: formulani yechish |
| GET | `/api/v1/board/<lesson_id>/pdf/` | `room.token` | PDF |
| GET | `/api/v1/board/periodic-table/` | kirgan | Davriy jadval ma'lumoti |

Chizilgan element (`stroke`) turi bo'yicha tekshiriladi. Masalan kod bloki: `{type: "code", text, language, x, y, size?, color?, w?}`; formula bloki LaTeX matn sifatida saqlanadi.
