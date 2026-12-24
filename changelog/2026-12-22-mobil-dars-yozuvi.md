# 2026-12-22: mobil ilovadan dars yozuvi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Telefon formatlari

**Endpointlar:** `POST /api/v1/lessons/<id>/recording/video/`, `.../recording/audio/` va ularning `finalize/` si

**Nima o'zgardi:** yozuv faqat brauzer yuboradigan WebM'dan yig'ilardi. Endi telefon yozadigan MP4, M4A va MKV ham yig'iladi. Bitta fayl qismlarga bo'lib yuborilsa ham, har bo'lak mustaqil MP4 bo'lsa ham ishlaydi. Brauzerda boshlanib telefonda davom etgan dars bitta yozuv bo'ladi.

**So'rov/javob farqi:** yo'q, maydonlar o'zgarmagan.

**Frontend nima qiladi:**

- Mobil: dars paytida bo'laklarni `session`, `index` va `started_at` bilan yuboring, oxirida `finalize`. To'liq tartib hujjatda.
- Mobil: MP4 ni yozgich to'xtagandan keyin yuboring, tugallanmagan MP4 ochilmaydi.
- Mobil: sinov darsi o'tkazib, `POST .../recording/video/` so'rovlari `204` olayotganini tekshiring. So'rov umuman ketmasa materiallarda faqat doska PDF'i ko'rinadi.
- Veb: hech narsa.

## 2. Profil rasmi

**Endpoint:** `POST /api/v1/auth/me/avatar/`, `DELETE /api/v1/auth/me/avatar/`

**Nima o'zgardi:** o'zgarmagan, endpoint avvaldan ishlaydi.

**Frontend nima qiladi:** mobil ilovada profil sahifasiga rasm tanlash va o'chirishni ulang.

## Tegishli hujjatlar

- [Dars yozuvini yuklash](../api/lessons/yozuv-yuklash.md)
- [Dars yozuvini ko'rish](../api/lessons/yozuvni-korish.md)
- [Profil](../api/auth/profil.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
