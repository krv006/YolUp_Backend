# Diqqat nazorati

Diqqat tekshiruvi, oynadan chiqish hodisalari va o'qituvchi signallari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/live/attention/?lesson_id=` | `room.token` | `{check: {id, due_at} \| null}` |
| POST | `/api/v1/live/attention/` | `room.token` | `{check_id}` -> `{answered_at}` |
| POST | `/api/v1/live/focus/` | `room.token` | `{lesson_id, kind: exit \| return}`. `exit` javobida `exit_count, threshold, parent_notified` |
| GET | `/api/v1/live/lesson/<lesson_id>/signals/` | `room.moderate` | `{away_students, pending_mic_requests, pending_camera_requests}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Tekshiruv vaqti tugagan; `kind` `exit` yoki `return` emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Tekshiruv yoki dars topilmadi |

## Bog'liq hujjatlar

- [Doska WebSocket hodisalari](../../websocket/doska.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
