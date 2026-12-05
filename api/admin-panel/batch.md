# Panel: bir nechta GET bitta so'rovda (batch)

Panel ochilganda bir vaqtda ketadigan so'rovlarni (profil, o'qituvchilar, murojaatlar, shikoyatlar, bildirishnomalar, tariflar) bitta `POST` ga yig'ish. Har bir ichki so'rov alohida chaqirilgandagidek ishlaydi: o'sha token, o'sha ruxsat (`user.manage`), o'sha camelCase javob va xato formati.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/admin/v1/batch` | har qanday kirgan foydalanuvchi (ichki so'rovlarda o'z ruxsati) | `{requests: [{id?, path}]}` -> `200 {results: [{id, status, body}]}` |

## Maydonlar

```json
{
  "requests": [
    {"id": "me", "path": "/api/admin/v1/me"},
    {"id": "roster", "path": "/api/admin/v1/teachers/roster"},
    {"id": "tickets", "path": "/api/admin/v1/support/tickets"},
    {"id": "complaints", "path": "/api/admin/v1/complaints"},
    {"id": "notifications", "path": "/api/admin/v1/notifications"},
    {"id": "plans", "path": "/api/admin/v1/plans/overview"}
  ]
}
```

- `requests`: 1 tadan 20 tagacha. Faqat GET.
- `path`: `/api/admin/v1/` yoki `/api/v1/` bilan boshlanadigan yo'l, query bilan birga. To'liq URL va batch manzilining o'zi qabul qilinmaydi.
- `id` (ixtiyoriy): javobni topish uchun. Berilmasa tartib raqami (`"0"`, `"1"`, ...).

Javob (tartib so'rovdagidek):

```json
{
  "results": [
    {"id": "me", "status": 200, "body": {"id": "...", "name": "...", "avatarUrl": null, "role": "Admin"}},
    {"id": "tickets", "status": 403, "body": {"success": false, "error": {"code": "permission_denied", "message": "...", "details": {}}}}
  ]
}
```

- `body` — o'sha endpoint alohida chaqirilganda qaytaradigan JSON (panel endpointlarida camelCase).
- Bittasining xatosi qolganlariga ta'sir qilmaydi: batch `200` qaytadi, har elementning `status` ini alohida tekshiring.
- Fayl va yuklab olish manzillari (masalan murojaat fayli) batch'ga kirmaydi (`400 not_json`), ularni to'g'ridan-to'g'ri oling.

Misol (TypeScript):

```ts
const { results } = await api.post('/api/admin/v1/batch', {
  requests: [
    { id: 'me', path: '/api/admin/v1/me' },
    { id: 'tickets', path: '/api/admin/v1/support/tickets' },
  ],
});
const byId = Object.fromEntries(results.map((r) => [r.id, r]));
if (byId.me.status === 200) setMe(byId.me.body);
```

React Query'da: bitta `useQuery(['panel-bootstrap'])` batch'ni chaqiradi, keyin har bir natija `queryClient.setQueryData` bilan o'z kalitiga (`['me']`, `['tickets']`, ...) yoziladi. Sahifalar o'z so'rovlarini avvalgidek ishlataveradi, lekin kesh tayyor bo'lgani uchun qayta so'ramaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `requests` bo'sh yoki 20 tadan ko'p; yo'l ruxsat etilmagan |
| 401 | Token yo'q yoki yaroqsiz |

Element ichidagi kodlar: endpointning o'z kodlari, shuningdek `404 not_found`, `400 not_json`, `500 server_error`.

## Eslatma: `?_rsc=` so'rovlari

Brauzer Network oynasidagi `?_rsc=...` so'rovlari (tariflar, oqituvchilar, murojaatlar, ...) backend API emas: Next.js yon menyudagi sahifalarni oldindan yuklaydi (prefetch). Ular xato emas. Kamaytirish kerak bo'lsa, yon menyudagi `<Link>` larga `prefetch={false}` qo'ying.

## Bog'liq hujjatlar

- [Modul indeksi](README.md)
- [Asosiy API batch](../tizim/batch.md)
