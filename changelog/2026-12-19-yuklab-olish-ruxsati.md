# 2026-12-19: guruhda fayllarni yuklab olish ruxsati

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yangi guruh sozlamasi

**Endpoint:** `PATCH /api/v1/chat/rooms/<id>/`

**Nima o'zgardi:** olib tashlangan "E'lon rejimi" tugmasi o'rniga "Yuklab olish" sozlamasi qo'shildi. Yoniq bo'lsa a'zolar fayl va
rasmni qurilmasiga saqlaydi, o'chiq bo'lsa faqat platforma ichida ko'radi. Guruh, klub va kanalda ishlaydi, odatda yoniq.

**So'rov/javob farqi:**

```json
{ "allow_downloads": false }
```

Javob: yangilangan xona. Unda yangi `allow_downloads`, `capabilities.download` va `capabilities.manage_downloads` bor.

**Frontend nima qiladi:**

1. Guruh ma'lumotlari sahifasida, e'lon rejimi turgan joyga "Fayllarni yuklab olish" tugmasini qo'ying. Faqat
   `capabilities.manage_downloads: true` bo'lganda ko'rsating.
2. `room_updated` va `chat_room_updated` kelganda `allow_downloads` ni yangilang. Ochiq chatdagi xabarlarda `capabilities` eski
   qolmasligi uchun xona va xabarlarni qayta so'rang.

## 2. Saqlash va ko'rish alohida

**Endpointlar:** `GET /api/v1/chat/attachments/<id>/`, `GET /api/v1/chat/files/<message_id>/`

**Nima o'zgardi:** saqlash uchun `?download=1` qo'shildi. Ruxsat yopiq bo'lsa `403`, `code: download_forbidden`. Parametrsiz so'rov
avvalgidek ko'rish uchun; faqat brauzer ko'rsata olmaydigan turlar yopiq guruhda `403` qaytaradi.

**Frontend nima qiladi:**

1. "Yuklab olish" / "Galereyaga saqlash" tugmasi doim `?download=1` bilan so'rasin.
2. Tugmani xabarda `capabilities.download`, fayllar ro'yxatida `can_download` `true` bo'lganda ko'rsating. Aks holda rasmni bosib
   turgandagi menyuda va "Ulashish" da ham saqlashni yashiring.
3. Yopiq guruhda rasm, video va PDF ni ilova ichidagi ko'rish oynasida oching, tashqi dasturga bermang. DOCX, XLSX, CSV, TXT uchun
   `preview_url` dan foydalaning. `preview_url: null` bo'lgan hujjatda "Bu guruhda yuklab olish yopiq" deb yozing.

## 3. Uzatish

**Endpointlar:** `POST /api/v1/chat/rooms/<id>/forward/`, `POST /api/v1/chat/messages/forward/`

**Nima o'zgardi:** yopiq guruhdagi faylli xabarni a'zo boshqa chatga uzata olmaydi (`403 download_forbidden`). Matnli xabar uzatiladi.

**Frontend nima qiladi:** "Uzatish" ni xabardagi `capabilities.forward` bo'yicha ko'rsating.

## Tegishli hujjatlar

- [Yuklab olish ruxsati](../api/chat/yuklab-olish-ruxsati.md)
- [Chat fayllari](../api/chat/fayllar.md)
- [Xona sozlamalari](../api/chat/xona-sozlamalari.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
