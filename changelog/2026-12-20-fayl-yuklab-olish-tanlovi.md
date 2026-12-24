# 2026-12-20: fayl yuborayotganda yuklab olishga ruxsat tanlovi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Fayl yuborish

**Endpoint:** `POST /api/v1/chat/rooms/<id>/send/` (va `/messages/`)

**Nima o'zgardi:** faylni yuborayotgan odam boshqalar uni saqlay oladimi, o'zi tanlaydi. Yopiq bo'lsa fayl faqat platforma ichida
ko'riladi, saqlab va boshqa chatga uzatib bo'lmaydi (guruh o'qituvchisi ham). Yuborgan odamning o'zi doim saqlay oladi.

**So'rov/javob farqi:** so'rovda ixtiyoriy `allow_download` (standart `true`), xabarda yangi `allow_download` maydoni:

```json
{ "id": "<uuid>", "allow_download": false, "capabilities": { "download": false, "forward": false } }
```

**Frontend nima qiladi:**

- Fayl tanlangandan keyingi yuborish oynasiga "Yuklab olishga ruxsat" almashtirgichini qo'ying, standart yoniq.
- "Saqlash" va "Uzatish" tugmalarini avvalgidek `capabilities.download` va `capabilities.forward` ga qarab ko'rsating, shunda qo'shimcha ish
  kerak emas. `allow_download: false` xabarda kichik qulf belgisi ko'rinsin.
- DOC, PPT, ZIP kabi platforma ichida ochilmaydigan fayl yopib yuborilsa, "Boshqalar bu faylni ocha olmaydi" deb ogohlantiring.
- Rasm va videoda brauzerning o'z saqlash menyusini ham yashiring (`controlsList="nodownload"`, o'ng tugma menyusi). Skrinshotni bu
  to'xtatmaydi.

## 2. Keyin o'zgartirish

**Endpoint:** `PATCH /api/v1/chat/messages/<id>/`

**Nima o'zgardi:** `{"allow_download": true | false}` qabul qilinadi, faqat xabarni yuborgan odam.

**So'rov/javob farqi:** javob to'liq xabar. Boshqalarga WebSocket orqali `message_updated`.

**Frontend nima qiladi:** o'z faylli xabari menyusiga "Yuklab olishni yopish" / "Yuklab olishga ruxsat berish" bandini qo'ying.

## Tegishli hujjatlar

- [Yuklab olish ruxsati](../api/chat/yuklab-olish-ruxsati.md)
- [Tahrirlash va o'chirish](../api/chat/tahrirlash-va-ochirish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
