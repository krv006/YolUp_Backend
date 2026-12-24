# 2026-12-02: Yangi admin panel API, matnli javob chegarasi, test qoralamasi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## Yangi admin panel API: `/api/admin/v1/`

- Dashboard, tariflar va obunalar, bildirishnomalar, o'qituvchilar, tizim, murojaatlar, shikoyatlar, e'lonlar. camelCase, URL oxirida `/` yo'q. Shu jumladan `POST teachers/<id>/extend-subscription`.
- **Frontend (admin panel):** [admin panel hujjatlari](../api/admin-panel/README.md).

## Uy vazifasi

- Matnli javob (`comment`, qoralama) chegarasi 2000 dan **10000** belgiga ko'tarildi. Frontend maydon chegarasini yangilasin.
- Fayl va savolsiz vazifaga faqat izoh maydonida yozilgan javob ham AI tekshiruvga yuboriladi.
- `ai_summary` har doim matn (yoki `null`); to'liq tuzilma `ai_result.summary` da.

## Testlar

- `POST /api/v1/quizzes/` da `status: draft` bo'lsa savolsiz qoralama yaratish mumkin; e'lon qilishda kamida 1 ta savol kerak.

## Tegishli hujjatlar

- [Admin panel](../api/admin-panel/README.md)
- [Topshirish](../api/homework/topshirish.md)
- [Testlar](../api/quizzes/testlar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
