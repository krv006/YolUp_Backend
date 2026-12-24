# 2026-12-05: bir nechta GET bitta so'rovda (`POST /api/v1/batch/`), `X-Client-Page` sarlavhasi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Batch endpoint

**Endpointlar:** yangi `POST /api/v1/batch/`.

**Nima o'zgardi:** sahifa ochilganda ketadigan ko'p GET so'rovni bitta so'rovga yig'ish mumkin. Body: `{"requests": [{"id": "me", "path": "/api/v1/auth/me/"}, ...]}` (20 tagacha, faqat GET, faqat `/api/v1/...` yo'llari). Javob: `{"results": [{"id", "status", "body"}]}`; `body` endpoint alohida chaqirilgandagi JSON bilan bir xil.

**So'rov/javob farqi:** yangi endpoint; mavjud endpointlar o'zgarmadi.

**Frontend nima qiladi:**

- Sahifa yuklanishida parallel ketadigan, bir-biriga bog'liq bo'lmagan GET'larni bitta batch'ga yig'ing (dashboard, chat, materiallar sahifalari).
- Har element `status` ini alohida tekshiring: bittasi xato bo'lsa ham batch `200`.
- Fayl, rasm, PDF va yuklab olish manzillarini batch'ga qo'shmang (`400 not_json`).

## 2. `X-Client-Page` sarlavhasi

**Endpointlar:** barcha `/api/v1/...` so'rovlari.

**Nima o'zgardi:** server har so'rovni qaysi sahifadan kelganini yozib boradi, shu bilan ortiqcha so'rov yuborayotgan sahifalar topiladi. CORS bu sarlavhaga ruxsat beradi.

**So'rov/javob farqi:** yo'q (sarlavha ixtiyoriy).

**Frontend nima qiladi:** API klientida har so'rovga `X-Client-Page: <sahifa nomi>` qo'shing (masalan `teacher/chats`; route nomi, ID'siz).

Batafsil: [Bir nechta GET bitta so'rovda](../api/tizim/batch.md).

## Tegishli hujjatlar

- [Batch](../api/tizim/batch.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
