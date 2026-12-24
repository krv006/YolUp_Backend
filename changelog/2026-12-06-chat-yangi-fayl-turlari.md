# 2026-12-06: chatda yangi fayl turlari (.md, arxivlar va boshqalar)

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Ruxsat etilgan turlar kengaytirildi

**Endpointlar:** `POST /api/v1/chat/rooms/<id>/send/` (fayl bilan) va meeting ichidagi chat panelida ham xuddi shu.

**Nima o'zgardi:** `.md` fayl «Bu turdagi fayl yuborib bo'lmaydi (.md)» xatosi bilan rad etilardi. Endi quyidagi turlar
ham qabul qilinadi:

- `.md` — platforma ichida matn sifatida ko'riladi (`preview_url`, `kind: "text"`);
- `.rtf .odt .ods .odp` va `.zip .rar .7z` — faqat yuklab olinadi, brauzerda ochilmaydi.

Hajm chegarasi o'zgarmadi: 20 MB.

**So'rov/javob farqi:** yo'q. Ilgari `400` bo'lgan turlar endi `201` qaytaradi.

**Frontend nima qiladi:** fayl tanlashdagi `accept` ro'yxatini yangilaydi (to'liq ro'yxat hujjatda). `.md` uchun
`preview_url` bo'lsa, matn ko'rish oynasini ochadi.

Batafsil: [Xabar yuborish: ruxsat etilgan fayl turlari](../api/chat/xabar-yuborish.md).

## Tegishli hujjatlar

- [Xabar yuborish](../api/chat/xabar-yuborish.md)
- [Fayllarni ko'rish](../api/chat/fayl-korish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
