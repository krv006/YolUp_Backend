# 2026-12-19: hamma username kichik harfda

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `username` doim kichik harfda

**Endpointlar:** `POST /api/v1/auth/register/`, `PATCH /api/v1/auth/me/`, o'quvchi hisobini yaratish,
`GET /api/v1/auth/username-available/` va `username` qaytadigan hamma javob.

**Nima o'zgardi:** login qanday yozilmasin, kichik harfga o'tkazib saqlanadi. Avval ochilgan loginlar ham o'tkaziladi. Kirishda harf
kattaligi avvalgidek farq qilmaydi, parolda esa muhim.

**So'rov/javob farqi:**

```json
{ "username": "Kamron" }
```

Javobda: `"username": "kamron"`. `username-available` ham `username` va `suggestions` ni kichik harfda qaytaradi.

**Frontend nima qiladi:**

1. Ro'yxatdan o'tish, profil va o'quvchi qo'shish formasida login maydonini yozish paytida kichik harfga o'tkazing, klaviaturaning
   avtomatik katta harfini o'chiring.
2. Saqlangandan keyin kiritilgan matnni emas, javobdagi `username` ni ko'rsating.
3. Qurilmada saqlangan `username` ni `GET /auth/me/` javobi bilan yangilang. Foydalanuvchini `username` emas, `id` bo'yicha solishtiring.

## 2. Login bo'yicha qidirish

**Endpointlar:** o'quvchini guruhga login bilan qo'shish, `POST /api/v1/chat/rooms/direct/request/` (`teacher`).

**Nima o'zgardi:** endi bu yerda ham harf kattaligi farq qilmaydi.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** hech narsa.

## Tegishli hujjatlar

- [Ro'yxatdan o'tish](../api/auth/royxatdan-otish.md)
- [Kirish](../api/auth/kirish.md)
- [Profil](../api/auth/profil.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
