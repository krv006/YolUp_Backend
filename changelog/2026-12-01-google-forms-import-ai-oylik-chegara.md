# 2026-12-01: Google Form'ni to'g'ri javoblar bilan import, AI oylik chegarasi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## Google Form'ni to'g'ri javoblar bilan import

- **Yangi endpointlar:** `quizzes/google-forms/status/`, `connect/`, `callback/`, `result/<nonce>/`.
- **Frontend:** `status.enabled: true` bo'lsa tugmani ko'rsating; oqim [Google Forms ulanishi](../api/quizzes/google-forms-oauth.md) da.

## AI uchun o'qituvchining oylik chegarasi

- O'qituvchining oylik AI chegarasi tugasa AI test yaratish ishi xato bilan tugaydi (xabar `error` da). Uy vazifasi tekshiruviga bu chegara 2026-12-04 dan qo'llanmaydi.
- **Frontend:** ish xatosi matnini ko'rsating.

## Tegishli hujjatlar

- [Google Forms ulanishi](../api/quizzes/google-forms-oauth.md)
- [AI bilan test yaratish](../api/quizzes/ai-test-yaratish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
