# 2026-12-19: kanal a'zosiz ham ochiladi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Kanal ochishda guruh yoki o'quvchi tanlash shart emas

**Endpointlar:** `POST /api/v1/chat/channels/`.

**Nima o'zgardi:** server xulqi o'zgarmadi, bu aniqlik kiritish. Faqat `title` majburiy, guruh va o'quvchilar ixtiyoriy.

**So'rov/javob farqi:** yo'q. Eng qisqa so'rov:

```json
{ "title": "Yangiliklar" }
```

Javob `201`, `members_count: 1` (faqat egasi), `courses: []`.

**Frontend nima qiladi:**

1. Kanal ochish oynasida guruh yoki o'quvchi tanlanmagan bo'lsa ham "Yaratish" tugmasi ishlasin; faqat nomni talab qiling.
2. Tanlov bo'lmasa `course_ids` va `student_ids` ni yubormang yoki `[]` yuboring.
3. A'zosiz kanalda "A'zo qo'shish" tugmasini ko'rsating (`POST /api/v1/chat/channels/<id>/members/`).

## Tegishli hujjatlar

- [Kanallar](../api/chat/kanallar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
