# 2026-12-05: shaxsiy chat bildirishnomalari, baholar `summary`

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Shaxsiy chat so'rovi bildirishnomaga ham yoziladi

**Endpointlar:** `POST /api/v1/chat/rooms/direct/request/`, `POST /api/v1/chat/rooms/direct/open/`, `POST /api/v1/chat/rooms/direct/respond/`; natija: `GET /api/v1/notifications/` (inbox), web push, mobil push.

**Nima o'zgardi:** avval so'rov faqat WebSocket (`chat_room`) bilan borardi: o'qituvchi ilovada bo'lmasa bilmasdi. Endi bildirishnomalar ro'yxatiga yoziladi va push ham boradi:

| `kind` | Kimga | Qachon |
|---|---|---|
| `chat.direct_request` | O'qituvchiga | Yangi so'rov |
| `chat.direct_open` | O'quvchi yoki ota-onaga | O'qituvchi chat ochdi |
| `chat.direct_accept` | O'quvchi yoki ota-onaga | So'rov qabul qilindi |

**So'rov/javob farqi:** REST javoblari o'zgarmadi. Bildirishnomada `link_type: "chat_room"`, `link_id` — xona id, `data: {room_id, reason, user_id}`. Bloklashda bildirishnoma yo'q.

**Frontend nima qiladi:** bildirishnoma bosilganda `link_type: "chat_room"` bo'yicha shaxsiy chatni oching (o'qituvchida so'rovlar bo'limi). Bildirishnoma sozlamalarida turlarni ko'rsatsangiz, shu uchtasini qo'shing (`muted_kinds`). `chat_room` WebSocket hodisasi avvalgidek keladi.

## 2. Baholar ro'yxatida `summary`

**Endpointlar:** `GET /api/v1/auth/me/ratings/`, `GET /api/v1/auth/teachers/<id>/ratings/`

**Nima o'zgardi:** ro'yxat sahifalangan (20 tadan), lekin o'rtacha baho va yulduzlar taqsimoti uchun ma'lumot yo'q edi. Ularni sahifadagi 20 ta bahodan hisoblash noto'g'ri natija beradi.

**So'rov/javob farqi:** javobga yangi `summary` maydoni qo'shildi (barcha baholar bo'yicha):

```json
{"count": 25, "next": "...", "previous": null, "results": [...],
 "summary": {"average": 4.7, "count": 25, "distribution": {"5": 20, "4": 4, "3": 0, "2": 0, "1": 1}}}
```

**Frontend nima qiladi:** "Mening baholarim" sahifasida o'rtacha (4,7) va yulduzlar chizig'ini `summary` dan oling. "So'nggi izohlar" ro'yxatini `next` bo'yicha sahifalab yuklang.

## Tegishli hujjatlar

- [Shaxsiy chat](../api/chat/shaxsiy-chat.md)
- [Bildirishnomalar inbox](../api/notifications/inbox.md)
- [O'qituvchiga qo'yilgan baholar](../api/auth/oqituvchi-baholari.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
