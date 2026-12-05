# Murojaatlar real vaqtda

Foydalanuvchi ilovasi va admin panel murojaatni sahifani yangilamasdan ko'radi: yangi murojaat, yangi xabar (ikkala tomondan), yopilish va baho darhol keladi.

## Kanal

`ws/notifications/?token=<access>` (ilova bo'ylab ochiq turadigan umumiy ulanish). Alohida obuna kerak emas.

## Serverdan mijozga

**Murojaat egasiga** (ilova, "Mening murojaatlarim"):

```json
{
  "type": "support_ticket",
  "reason": "message",
  "ticket": { "id": "...", "number": 1002, "status": "answered", "messages": [ ... ] }
}
```

`ticket` — `GET /api/v1/support/tickets/<id>/` javobi bilan bir xil (snake_case, xabarlar va biriktirmalar bilan, egasining ko'rinishida: `unread`, `queue_position`).

**Support xodimlariga** (admin, super admin; admin panel):

```json
{
  "type": "supportTicket",
  "reason": "created",
  "ticket": { "id": "...", "number": 1002, "status": "open", "requester": { ... }, "messages": [ { "from": "user", "text": "...", "sentAt": "..." } ] }
}
```

`ticket` — `GET /api/admin/v1/support/tickets` ro'yxatining bitta elementi bilan bir xil (camelCase).

| `reason` | Qachon |
|---|---|
| `created` | Yangi murojaat ochildi |
| `message` | Foydalanuvchi yoki support yangi xabar yozdi (holat `open` / `answered` ga o'tadi) |
| `closed` | Murojaat yopildi (qaysi tomondan bo'lsa ham) |
| `rated` | Foydalanuvchi yopilgan murojaatni baholadi |

Hodisa amalni bajargan tomonga ham keladi (boshqa tab yoki qurilmalar uchun); u o'zi yuborgan javob bilan bir xil, qayta yozilsa zarari yo'q.

## Frontend nima qiladi

- **Ilova:** `support_ticket` kelganda murojaatni `ticket.id` bo'yicha ro'yxatda almashtiring (yo'q bo'lsa qo'shing). Shu murojaat ochiq turgan bo'lsa, suhbatni `ticket.messages` bilan yangilang va holat belgisini (`Ochiq`, `Javobli`, `Yopilgan`) `ticket.status` dan oling.
- **Admin panel:** `ws/notifications/` ga ulaning (admin access token bilan). `supportTicket` kelganda ro'yxatdagi elementni `id` bo'yicha almashtiring yoki tepaga qo'shing, filtr sanoqlarini (`Ochiq`, `Javob berilgan`, `Yopilgan`, `Hammasi`) qayta hisoblang, ochiq murojaat suhbatini yangilang. React Query'da: `queryClient.setQueryData(['tickets'], ...)`.
- Ulanish uzilib qayta ulanganda ro'yxatni REST'dan bir marta qayta oling (uzilish paytidagi hodisalar qayta yuborilmaydi).

## Bog'liq hujjatlar

- [Modul indeksi](README.md)
- [Murojaatlar](murojaatlar.md)
- [Panel: support murojaatlari](../admin-panel/support.md)
- [Bildirishnoma WebSocket](../../websocket/bildirishnomalar.md)
