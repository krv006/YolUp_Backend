# 2026-12-05: CSV, XLSX, TXT, DOCX chat ichida ko'rinadi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `preview_url` va ko'rish endpointi

**Endpointlar:** yangi `GET /api/v1/chat/attachments/<id>/preview/`, `GET /api/v1/chat/files/<message_id>/preview/`; yangi maydon `preview_url`: xabar `attachments[]` ichida va `GET /api/v1/chat/rooms/<id>/attachments/` ro'yxatida.

**Nima o'zgardi:** guruh chatiga tashlangan CSV (va boshqa hujjatlar) bosilganda "Bu turdagi faylni brauzerda ko'rib bo'lmaydi" chiqardi: brauzer bunday faylni o'zi ochmaydi, yuklab olish esa yopiq. Endi server faylni o'qib JSON qaytaradi:

- CSV, XLSX -> `{kind: "table", columns, rows, total_rows, truncated}` (XLSX'da `sheet`, `sheets` ham);
- TXT, DOCX -> `{kind: "text", text, truncated}`.

**So'rov/javob farqi:** biriktirmalarda yangi `preview_url` (satr yoki `null`). Qolgan maydonlar o'zgarmadi. Xatolar: `400 preview_unavailable`, `400 preview_failed`.

**Frontend nima qiladi:**

- Fayl modalida: rasm, video, audio, PDF avvalgidek `url` bilan. `preview_url` bo'lsa, uni oling: `kind: "table"` bo'lsa jadval (sarlavha `columns`, qatorlar `rows`), `kind: "text"` bo'lsa `pre-wrap` matn. `truncated: true` bo'lsa pastda "Faylning bir qismi ko'rsatildi (N qatordan 500 tasi)" yozing (`total_rows`).
- `preview_url: null` va brauzer ochmaydigan tur bo'lsa, hozirgi "ko'rib bo'lmaydi" xabari qoladi.
- Matnni HTML sifatida chizmang.

Batafsil: [Faylni platforma ichida ko'rish](../api/chat/fayl-korish.md).

## Tegishli hujjatlar

- [Faylni platforma ichida ko'rish](../api/chat/fayl-korish.md)
- [Chat fayllari](../api/chat/fayllar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
