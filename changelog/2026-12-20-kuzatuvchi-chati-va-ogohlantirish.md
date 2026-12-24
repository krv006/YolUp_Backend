# 2026-12-20: kuzatuvchi chati, oxirgi faollik va darsdan chiqish xabari

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Kuzatuvchining oxirgi faolligi real vaqtda

**Endpoint:** `ws/notifications/`, `ws/chat/<room_id>/`, hodisa `presence`

**Nima o'zgardi:** avval ilovasida WebSocket ochiq bo'lmagan foydalanuvchining vaqti bazada yangilanar, lekin suhbatdoshiga hodisa
bormasdi. Endi API so'rovlaridagi faollik ham `presence` bo'lib boradi. Kuzatuvchi farzandining holatini chatsiz ham real vaqtda oladi.

**So'rov/javob farqi:** hodisa shakli o'zgarmagan. `GET /auth/links/` dagi `is_online` endi ochiq ulanishga qarab hisoblanadi.

**Frontend nima qiladi:**

- Kuzatuvchi ilovasi ham boshqa rollar kabi kirgan zahoti `ws/notifications/` ni ochsin, yashirilganda `away`, qaytganda `active`
  yuborsin. Busiz kuzatuvchi hech qachon "onlayn" ko'rinmaydi.
- Chat sarlavhasi `presence` ni **hamma rol** uchun qayta ishlasin: `user_id` sarlavhadagi odamga teng bo'lsa `is_online` va
  `last_seen_at` almashtiriladi. Rolga qarab filtrlamang.
- Kuzatuvchidagi farzand kartasi ham shu hodisa bilan yangilansin.

## 2. Kuzatuvchidan farzandi va o'qituvchiga chat

**Endpoint:** `POST /api/v1/chat/rooms/direct/open/ {user_id}`, `GET /api/v1/chat/rooms/teachers/?child=<id>`

**Nima o'zgardi:** kuzatuvchi farzandi bilan va farzandining o'qituvchilari bilan so'rovsiz chat ochadi. O'quvchi ham o'z kuzatuvchisiga
yozadi.

**So'rov/javob farqi:** `direct/open/` endi kuzatuvchi va o'quvchiga ham ochiq. Javob xona, `id` bilan chatni oching. Takror chaqirsa
o'sha xona qaytadi. Qidiruvdagi `can_message` bu juftliklarda `write`.

**Frontend nima qiladi:** farzand profiliga ikkita tugma:

- "Farzandga yozish": `direct/open/` ga farzand id'si.
- "O'qituvchiga yozish": `teachers/?child=<farzand id>` ro'yxati (bitta bo'lsa to'g'ridan-to'g'ri), tanlangani `direct/open/` ga.

## 3. Necha marta chiqqanda xabar kelsin

**Endpoint:** `PATCH /api/v1/auth/links/<id>/ {"focus_alert_after": 5}`

**Nima o'zgardi:** farzand darsdan belgilangan marta chiqqanda kuzatuvchiga `focus.alert` bildirishnomasi keladi (avval faqat davomatda belgi
qo'yilardi). Sonni kuzatuvchi har farzandi uchun o'zi tanlaydi: 1 dan 20 gacha, standart 3.

**So'rov/javob farqi:** bog'lanishda yangi `focus_alert_after`.

**Frontend nima qiladi:**

- Farzand sozlamalariga "Darsdan necha marta chiqqanda xabar berilsin" tanlovini qo'ying, standart 3.
- `focus.alert` ni bildirishnomalar ro'yxatida ko'rsating, bosilganda `link_id` darsini oching.
- O'quvchi tomonda matnga "3" ni qotirib yozmang, `POST /live/focus/` javobidagi `threshold` ni ishlating.

## Tegishli hujjatlar

- [Onlayn holat](../websocket/onlayn-holat.md)
- [Shaxsiy chat](../api/chat/shaxsiy-chat.md)
- [Ota-ona va farzand bog'lanishi](../api/auth/ota-ona-boglanishi.md)
- [Diqqat nazorati](../api/live/diqqat-nazorati.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
