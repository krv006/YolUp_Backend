# 2026-12-22: bildirishnoma turlari hujjati

**Holat: backend o'zgarmagan.**

## 1. Hujjatda yo'q turlar yozildi

**Kanal:** `ws/notifications/`, push va `GET /api/v1/notifications/`

**Nima o'zgardi:** ilgari hujjatda bo'lmagan 27 ta `kind` alohida faylga yozildi: qachon va kimga borishi, sarlavhasi, havolasi va `data` maydonlari. Backend bu turlarni avval ham yuborgan.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** bosilganda ochiladigan sahifani shu jadval bilan solishtiring. `recording_ready` da `link_id` yozuv emas, dars id ekaniga e'tibor bering. Notanish `kind` ni `title` va `body` bilan oddiy ko'rsating.

## Tegishli hujjatlar

- [Bildirishnoma turlari](../api/notifications/bildirishnoma-turlari.md)
- [Bildirishnomalar ro'yxati](../api/notifications/inbox.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
