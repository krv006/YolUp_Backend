# 2026-12-05: "Hozir onlayn" noto'g'ri qolib ketishi tuzatildi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Uzilgan ulanish foydalanuvchini "onlayn" qoldirmaydi

**Endpointlar:** `GET /api/v1/chat/rooms/`, `GET /api/v1/chat/rooms/<id>/` (`other_user.is_online`, `other_user.last_seen_at`), xona a'zolari (`is_online`), WebSocket `ws/notifications/` hodisasi `presence`.

**Nima o'zgardi:** avval WebSocket ulanishi yopilish xabarisiz uzilsa (tarmoq uzildi, telefon ilovani to'xtatdi, ulanish server tomonidan qayta o'rnatildi), foydalanuvchi soatlab "Hozir onlayn" ko'rinib qolardi va "oxirgi faollik" yangilanmasdi. Endi:

- har bir faol ulanish o'zini server tomonda davriy tasdiqlaydi; tasdiqlanmagan ulanish ko'pi bilan 75 soniyada hisobdan chiqadi;
- qolgan oxirgi ulanish yopilsa yoki `away` yuborsa, foydalanuvchi darhol oflayn bo'ladi va suhbatdoshlarga `presence` (`is_online: false`) boradi;
- faol ulanish davomida `last_seen_at` taxminan 2 daqiqada bir yangilanadi.

**So'rov/javob farqi:** yo'q. Maydonlar va hodisalar shakli o'zgarmadi.

**Frontend nima qiladi:**

- `visibilitychange` da `presence away` / `active` yuborishni davom ettiring (hozirgi koddagi `sendPresence` to'g'ri).
- WebSocket qayta ulanganda ochiq suhbat xonasini REST'dan qayta oling: uzilish paytidagi `presence` hodisalari o'tkazib yuborilgan bo'lishi mumkin.
- `is_online: false` bo'lsa sarlavhada `last_seen_at` dan "5 daqiqa oldin" kabi matn ko'rsating ([qoida](../websocket/onlayn-holat.md#restdagi-qiymatlar)).

## Tegishli hujjatlar

- [Onlayn holat va oxirgi faollik](../websocket/onlayn-holat.md)
- [Bildirishnoma WebSocket](../websocket/bildirishnomalar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
