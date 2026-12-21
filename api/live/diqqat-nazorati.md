# Diqqat nazorati

Diqqat tekshiruvi, oynadan chiqish hodisalari va o'qituvchi signallari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/live/attention/?lesson_id=` | `room.token` | `{check: {id, due_at} \| null}` |
| POST | `/api/v1/live/attention/` | `room.token` | `{check_id}` -> `{answered_at}` |
| POST | `/api/v1/live/focus/` | `room.token` | `{lesson_id, kind: exit \| return}`. `exit` javobida `exit_count, threshold, parent_notified` |
| GET | `/api/v1/live/lesson/<lesson_id>/signals/` | `room.moderate` | `{away_students, pending_mic_requests, pending_camera_requests}` |

## Kuzatuvchiga xabar

Farzand bitta darsdan belgilangan martadan ko'p chiqsa, kuzatuvchiga `focus.alert` bildirishnomasi keladi (`ws/notifications/`, web va
mobil push):

```json
{
  "kind": "focus.alert", "link_type": "lesson", "link_id": "<lesson_id>",
  "description": "Ali Valiyev darsdan 3 marta chiqib ketdi · Ingliz tili",
  "data": {"student_id": "...", "lesson_id": "...", "course_id": "...", "course_title": "...", "name": "...", "exit_count": 3}
}
```

- Chegarani har kuzatuvchi har farzandi uchun o'zi tanlaydi: `PATCH /api/v1/auth/links/<id>/ {"focus_alert_after": 5}`, standart 3.
- Bitta dars uchun har kuzatuvchiga bir marta. `muted_kinds` ga `focus.alert` qo'shsa yoki `analytics` roziligi o'chiq bo'lsa kelmaydi.
- `POST /live/focus/` javobidagi `threshold` — kuzatuvchilar tanlagan eng kichik qiymat (kuzatuvchi bo'lmasa 3).

Hodisa faqat dars **jonli** paytida va faqat shu guruh o'quvchisidan hisobga olinadi. Dars tugagach sahifani yopish "darsdan chiqdi" emas, kuzatuvchiga xabar ketmaydi (2026-12-22).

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
