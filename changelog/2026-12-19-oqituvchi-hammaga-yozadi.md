# 2026-12-19: o'qituvchi qidiruvdagi hammaga yoza oladi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Qidiruv natijasida `can_message: "write"`

**Endpointlar:** `GET /api/v1/auth/users/search/?q=`, `GET /api/v1/search/?type=people&q=`

**Nima o'zgardi:** o'qituvchiga begona o'quvchi, kuzatuvchi va boshqa o'qituvchilar `none` bilan qaytar edi. Endi `write`.

**So'rov/javob farqi:**

```json
{ "id": "<uuid>", "username": "ali", "role": "student", "room_id": null, "direct_status": null, "can_message": "write" }
```

**Frontend nima qiladi:** "Yozish" tugmasini rolga qarab emas, `can_message` bo'yicha ko'rsating. "Faqat o'z o'quvchingiz" kabi
cheklov ilovada qo'lda yozilgan bo'lsa, olib tashlang.

## 2. Chatni ochish

**Endpoint:** `POST /api/v1/chat/rooms/direct/open/`

**Nima o'zgardi:** `user_id` istalgan o'quvchi, kuzatuvchi yoki tasdiqlangan o'qituvchi bo'lishi mumkin. Avval begonalarga `403` edi.
Chat darhol `active`, ikkinchi tomonga `chat_room` hodisasi va bildirishnoma boradi, u ham javob yoza oladi.

**So'rov/javob farqi:** shakli o'zgarmagan.

**Frontend nima qiladi:** qidiruvda odam bosilganda `room_id` bo'lsa o'sha xonani oching, `null` bo'lsa `direct/open/` ni chaqirib,
javobdagi xonaga o'ting.

## 3. Ikki o'qituvchi suhbati

**Endpointlar:** `direct/open/`, `direct/respond/`

**Nima o'zgardi:** yangi juftlik: `other_user.role` endi o'qituvchida ham `teacher` bo'lishi mumkin. Ikkalasi ham bloklay oladi,
bloklangan chatni faqat bloklagan odam ochadi (ikkinchisiga `403`, qidiruvda `none`).

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** chat sarlavhasi va ro'yxatda suhbatdoshni `other_user` dan oling, "men o'qituvchi, u o'quvchi" deb
taxmin qilmang. "Bloklash" tugmasini shaxsiy chatda har qanday o'qituvchiga ko'rsating.

## 4. Spam

**Endpoint:** `POST /api/v1/chat/rooms/<id>/report/`

**Nima o'zgardi:** endpoint o'zgarmagan, lekin endi begona o'qituvchi ham yozishi mumkin.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** o'quvchi va kuzatuvchining shaxsiy chatida "Shikoyat qilish" tugmasi ko'rinib tursin.

## Tegishli hujjatlar

- [Shaxsiy chat](../api/chat/shaxsiy-chat.md)
- [Foydalanuvchi qidirish](../api/auth/foydalanuvchi-qidirish.md)
- [Shikoyat](../api/chat/shikoyat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
