# Panel: real vaqt (WebSocket)

Admin panel `ws/notifications/` ga ulanadi va sahifani yangilamasdan quyidagilarni oladi:

- murojaatlar ro'yxati va suhbatdagi o'zgarishlar;
- sidebar raqamlari;
- seansi yopilsa, panel adminni chiqaradi.

## Ulanish

`wss://<backend>/ws/notifications/?token=<access>`

- Token — panel `POST /api/v1/auth/login/` yoki `POST /api/v1/auth/2fa/login/` dan oladigan oddiy access token. Faol
  akkauntning har qanday tokeni qabul qilinadi. Admin, super admin va superuser support xodimi hisoblanadi.
- Umumiy qoidalar (heartbeat `ping`/`pong`, yopilish kodlari, qayta ulanish): [WebSocket](../../umumiy/websocket.md).

## Token yangilanganda

- Ochiq ulanish token muddati tugaganda **yopilmaydi**. Refresh qilingandan keyin ham u ochiq qoladi, uni qayta ochish
  shart emas.
- Ulanish `4401` bilan quyidagi hollarda yopiladi:
  - seans yopilganda (chiqish, parol almashtirish, qurilmani chiqarish). Shu ulanishning o'ziga oldin
    `{"type": "session_revoked", "session_id"}` keladi;
  - muddati o'tgan yoki yaroqsiz token bilan ulanishga urinilganda.
- `4401` kelganda tokenni refresh qilib, qayta ulaning. Refresh ham rad etilsa, adminni login sahifasiga chiqaring.

## Hodisalar

| `type` | Qachon | Panel nima qiladi |
|---|---|---|
| `supportTicket` | Murojaat yaratildi, xabar keldi, yopildi yoki baholandi (`reason`: `created` \| `message` \| `closed` \| `rated`) | Ro'yxat va suhbatni `ticket` bilan yangilaydi, `GET /badges` ni qayta so'raydi |
| `session_revoked` | Shu foydalanuvchining biror seansi yopildi | `session_id` o'z tokenidagi `sid` ga teng bo'lsa, chiqaradi |
| `notification` | Adminga shaxsiy bildirishnoma | Odatdagidek |

Sidebar raqamlari (`pendingApplicants`, `openTickets`, `newComplaints`) uchun alohida hodisa **yo'q**. `supportTicket`
kelganda, sahifa ko'rinadigan bo'lganda (`visibilitychange`) va qayta ulangandan keyin `GET /api/admin/v1/badges` ni
qayta so'rang. Yangi ariza va shikoyatlar uchun panel ochiq paytda shu so'rovni 60 soniyada bir marta takrorlash
yetarli.

## Bog'liq hujjatlar

- [Murojaatlar](support.md)
- [Bildirishnomalar va belgilar](bildirishnomalar-va-belgilar.md)
- [WebSocket umumiy qoidalari](../../umumiy/websocket.md)
- [Modul indeksi](README.md)
