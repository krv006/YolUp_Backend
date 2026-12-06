# Faylni platforma ichida ko'rish

Brauzer o'zi ochmaydigan hujjatlarni (CSV, XLSX, TXT, MD, DOCX) chat ichida ko'rsatish. Server faylni o'qib, JSON ko'rinishida qaytaradi; mijoz uni jadval yoki matn sifatida chizadi. Fayl yuklab olinmaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/chat/attachments/<attachment_id>/preview/` | `chat.use`, xona a'zosi | Jadval yoki matn (pastga qarang) |
| GET | `/api/v1/chat/files/<message_id>/preview/` | `chat.use`, xona a'zosi | Xuddi shu, eski bitta-fayl xabarlari uchun |

Manzilni o'zingiz yasamang: xabardagi `attachments[].preview_url` va "Fayllar" tabidagi `results[].preview_url` dan oling. `null` bo'lsa, fayl bu yo'l bilan ko'rilmaydi.

## Qaysi fayl qanday ochiladi

| Tur | Qanday ochiladi |
|---|---|
| Rasm, video, audio, PDF | Brauzerning o'zida: `url` (`thumbnail_url` rasm eskizi) |
| CSV, XLSX | `preview_url` -> `kind: "table"` |
| TXT, MD, DOCX | `preview_url` -> `kind: "text"` (MD xom matn sifatida; mijoz xohlasa Markdown sifatida chizadi) |
| DOC, XLS, PPT, PPTX | Ko'rish yo'q (`preview_url: null`): fayl kartasi va nomi ko'rsatiladi |

## Javob

Jadval (CSV, XLSX):

```json
{
  "name": "kategoriyalar.csv",
  "mime_type": "text/csv",
  "kind": "table",
  "columns": ["id", "nomi"],
  "rows": [["1", "Kitoblar"], ["2", "Ruchkalar"]],
  "total_rows": 2,
  "truncated": false
}
```

- `columns` — birinchi qator (sarlavha). `rows` — qolgan qatorlar, har biri `columns` bilan bir xil uzunlikda, hamma qiymat satr.
- `total_rows` — fayldagi bo'sh bo'lmagan qatorlar soni (sarlavhasiz).
- `truncated: true` — fayl to'liq ko'rsatilmadi: 500 qator, 50 ustun, katakda 500 belgi chegarasi.
- XLSX'da qo'shimcha: `sheet` (ko'rsatilgan birinchi varaq nomi), `sheets` (hamma varaqlar nomi).
- CSV kodirovkasi (UTF-8, Excel'ning kirill kodirovkasi) va ajratgich (`,` `;` tab `|`) avtomatik aniqlanadi.

Matn (TXT, DOCX):

```json
{"name": "reja.docx", "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
 "kind": "text", "text": "1-dars\nMavzu", "truncated": false}
```

- `text` — 200 000 belgigacha. DOCX'dagi jadvallar matn oxirida, ustunlar tab bilan ajratilgan.
- Matnni `white-space: pre-wrap` bilan ko'rsating; HTML sifatida emas.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `preview_unavailable`: bu turdagi fayl ko'rilmaydi; `preview_failed`: fayl buzilgan yoki formati noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Xona a'zosi emas |
| 404 | Fayl topilmadi, xabar o'chirilgan yoki siz uchun yashirilgan |

## Bog'liq hujjatlar

- [Chat fayllari](fayllar.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Modul indeksi](README.md)
