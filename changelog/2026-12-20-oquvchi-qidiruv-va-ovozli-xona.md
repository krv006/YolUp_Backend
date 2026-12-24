# 2026-12-20: o'quvchi qidiruvi, guruhlar ro'yxati va ovozli xona

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. O'quvchi o'qituvchini username orqali qidiradi

**Endpoint:** `GET /api/v1/auth/users/search/?q=<matn>&role=teacher`

**Nima o'zgardi:** yangi ixtiyoriy parametr `role`: `teacher`, `student` yoki `parent`. Berilsa faqat shu roldagilar chiqadi.

**So'rov/javob farqi:** javob shakli o'zgarmagan (massiv, 20 tagacha):

```json
[{ "id": "<uuid>", "name": "Ali Valiyev", "username": "ali", "role": "teacher", "avatar": null,
   "room_id": null, "direct_status": null, "can_message": "request" }]
```

Noto'g'ri `role` da `400`.

**Frontend nima qiladi:** o'quvchi bosh sahifasiga qidiruv maydonini qo'ying.

- Yozish davomida o'zi qidirsin: kamida 2 belgi, oxirgi harfdan keyin 300-400 ms kutib so'rov yuboring. Eski so'rov javobini tashlab
  yuboring.
- Natijada ism, `@username` va rasm. Topilmasa "Bunday o'qituvchi topilmadi".
- Begona o'qituvchi faqat username bo'yicha topiladi, ism bo'yicha emas. Maydonda "O'qituvchi username'i" deb yozib qo'ying.

## 2. O'quvchiga hamma guruhlar ko'rsatilmaydi

**Endpoint:** `GET /api/v1/courses/catalog/`

**Nima o'zgardi:** o'quvchiga bu ro'yxat endi bo'sh qaytadi. Yangi `?teacher=<id yoki username>` berilsa, shu o'qituvchining ochiq
guruhlari chiqadi. Yopiq guruhlar (`is_listed: false`) avvalgidek ko'rinmaydi. Ota-onaga `teacher` siz so'rov o'zgarmagan.

**So'rov/javob farqi:** javob shakli o'zgarmagan (sahifalangan).

**Frontend nima qiladi:**

- O'quvchi bosh sahifasidan "Hamma guruhlar" bo'limini olib tashlang. `GET /courses/` (o'z guruhlari) qoladi.
- Qidiruvda o'qituvchi bosilganda `catalog/?teacher=<id>` ni so'rab, guruhlarini ko'rsating. "Qo'shilish" tugmasi avvalgidek
  `POST /courses/<id>/enroll/`.
- Guruhsiz yangi o'quvchiga bo'sh sahifa o'rniga qidiruv va "Taklif kodi bilan qo'shilish" ni ko'rsating.

## 3. Ovozli xonani faqat o'qituvchi ochadi

**Endpoint:** `POST /api/v1/voice-rooms/`

**Nima o'zgardi:** o'quvchidan `voice.create` ruxsati olib tashlandi, so'rovga `403`. Ochiq xonaga kirish, qo'l ko'tarish va kirish
so'rovi o'quvchida avvalgidek ishlaydi.

**So'rov/javob farqi:** shakli o'zgarmagan.

**Frontend nima qiladi:** "Ovozli xona ochish" tugmasini faqat guruh o'qituvchisiga ko'rsating. O'quvchida faqat ochiq xonaga
"Qo'shilish" tugmasi qoladi.

## Tegishli hujjatlar

- [Foydalanuvchi qidirish](../api/auth/foydalanuvchi-qidirish.md)
- [Guruhga qo'shilish](../api/lessons/guruhga-qoshilish.md)
- [Ovozli xonalar](../api/voice-rooms/xonalar.md)
- [Rollar va ruxsatlar](../umumiy/rollar-va-ruxsatlar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
