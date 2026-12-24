# 2026-12-19: profil rasmi va profilni tahrirlash

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Rasm manzili hamma joyda to'liq

**Endpointlar:** foydalanuvchi, guruh yoki xona rasmi qaytadigan hamma javob va WebSocket hodisalari.

**Nima o'zgardi:** ayrim javoblarda (chat xabaridagi `sender.avatar`, `other_user.avatar`, guruh a'zolari, kontaktlar, tahlil,
jonli dars) manzil domensiz, `/media/avatars/...` ko'rinishida kelar va rasm ochilmas edi. Endi hammasi to'liq manzil.

```json
{ "avatar": "https://<API_DOMENI>/media/avatars/a.png" }
```

**Frontend nima qiladi:** agar kodda rasm oldiga domen qo'lda qo'shilayotgan bo'lsa, olib tashlang yoki faqat manzil `/` bilan
boshlanganda qo'shing. Aks holda domen ikki marta yozilib qoladi.

## 2. Rasm yuklash: `POST /api/v1/auth/me/avatar/`

Hamma rol uchun (o'quvchi, o'qituvchi, kuzatuvchi). Multipart, maydon nomi `avatar` (`image` ham qabul qilinadi). JPEG, PNG yoki WebP,
10 MB gacha. Javob `200`, `GET /auth/me/` bilan bir xil obyekt. Xato rasmda `400`. `DELETE` rasmni o'chiradi (`204`).
Avvalgi usul, `PATCH /auth/me/` multipart `avatar` bilan, ham ishlayveradi; unga ham shu cheklovlar qo'llanadi.

## 3. O'quvchi profilini tahrirlash

`PATCH /api/v1/auth/me/` o'quvchi uchun ham ochiq. Faqat o'zgargan maydonlarni yuboring: `first_name`, `last_name`, `middle_name`,
`username`, `birth_date` (`YYYY-MM-DD`), `city`, `bio`, `grade`. Telefon va email alohida, kod bilan o'zgaradi.

**Frontend nima qiladi:**

1. O'quvchi (va kuzatuvchi) profil sahifasiga "Tahrirlash" oynasi va rasm ustiga kamera tugmasini qo'shing.
2. Yuklangandan keyin javobdagi `avatar` ni darhol ko'rsating va saqlangan profilni yangilang.
3. Profil, chat, a'zolar ro'yxati va reytingda `avatar` ni chizing; ism harflarini faqat `avatar: null` bo'lsa ko'rsating.
4. HEIC rasm qabul qilinmaydi: iPhone'da yuborishdan oldin JPEG ga aylantiring.

## Tegishli hujjatlar

- [Profil](../api/auth/profil.md)
- [Email va telefonni tasdiqlash](../api/auth/email-va-telefon.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
