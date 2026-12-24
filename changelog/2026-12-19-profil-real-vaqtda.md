# 2026-12-19: profil rasmi va ismi real vaqtda almashadi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yangi `user_updated` hodisasi

**Endpoint:** `ws/notifications/`. Hodisani `POST`/`DELETE /auth/me/avatar/` va `PATCH /auth/me/` (`avatar`, `first_name`, `last_name`,
`username`) yuboradi.

**Nima o'zgardi:** avval rasm yoki ism o'zgarganda boshqa ekran va qurilmalarga xabar kelmas, eskisi sahifa yangilanguncha qolar edi.

**So'rov/javob farqi:**

```json
{ "type": "user_updated",
  "user": { "id": "<uuid>", "username": "ali", "first_name": "Ali", "last_name": "Valiyev", "name": "Ali Valiyev",
            "role": "student", "avatar": "https://<API_DOMENI>/media/avatars/a.png" } }
```

**Kimga keladi:** o'zining hamma qurilmasiga, umumiy guruh, klub yoki kanal a'zolariga, shaxsiy chatdagi suhbatdoshga va bog'langan
ota-ona yoki farzandga.

**Frontend nima qiladi:**

1. Foydalanuvchilarni `id` bo'yicha bitta umumiy joyda (store) saqlang va hodisa kelganda shu yozuvni yangilang. Shunda profil,
   chatlar ro'yxati, chat sarlavhasi, xabar yonidagi rasm, a'zolar ro'yxati va reyting bir vaqtda almashadi.
2. `user.id` o'zingizniki bo'lsa, saqlangan `me` ni ham yangilang (boshqa qurilmada tahrirlangan bo'lishi mumkin).
3. Rasmni yuklagan ekranda `POST` javobidagi `avatar` ni darhol qo'ying, hodisani kutmang.
4. `ws/notifications/` ulanishini butun ilova bo'ylab ochiq tuting, faqat chat sahifasida emas. Ulanish uzilib qayta
   tiklansa, ochiq ekran ma'lumotini qayta so'rang: uzilgan paytdagi hodisalar qayta yuborilmaydi.

## Tegishli hujjatlar

- [Bildirishnoma WebSocket](../websocket/bildirishnomalar.md)
- [Profil](../api/auth/profil.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
