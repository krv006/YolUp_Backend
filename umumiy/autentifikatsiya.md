# Autentifikatsiya (JWT)

Har bir himoyalangan so'rovda:

```
Authorization: Bearer <access>
```

- `access` token 60 daqiqa, `refresh` token 7 kun yashaydi.
- Refresh **aylanadi**: `POST /api/v1/auth/token/refresh/` javobidagi yangi `refresh` ni saqlang, eskisi bekor bo'ladi.
- Seans bekor qilinsa (chiqish, qurilmani chiqarib yuborish), shu seansning `access` tokeni ham darhol `401` qaytaradi. Bunda foydalanuvchini kirish sahifasiga qaytaring.

Kirish so'rovi, ikki bosqichli himoya va javob shakllari: [Kirish (login)](../api/auth/kirish.md). Token yangilash va chiqish: [Tokenlar va chiqish](../api/auth/tokenlar-va-chiqish.md).

## Bog'liq hujjatlar

- [Google va Apple orqali kirish](../api/auth/ijtimoiy-kirish.md)
- [Ro'yxatdan o'tish](../api/auth/royxatdan-otish.md)
- [Faol seanslar](../api/auth/seanslar.md)
- [Umumiy shartnoma indeksi](README.md)
