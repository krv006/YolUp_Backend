# Bir nechta GET bitta so'rovda (batch)

Sahifa ochilganda bir vaqtda ketadigan 5-15 ta GET so'rovni (profil, ro'yxat, sanoqlar, ...) bitta `POST` ga yig'ish. Har bir ichki so'rov oddiy so'rovdek ishlaydi: o'sha token, o'sha ruxsat, o'sha javob va xato formati.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/batch/` | har qanday kirgan foydalanuvchi | `{requests: [{id?, path}]}` -> `200 {results: [{id, status, body}]}` |

## Maydonlar

So'rov:

```json
{
  "requests": [
    {"id": "me", "path": "/api/v1/auth/me/"},
    {"id": "unread", "path": "/api/v1/notifications/unread-count/"},
    {"id": "rooms", "path": "/api/v1/chat/rooms/?limit=20"}
  ]
}
```

- `requests`: 1 tadan 20 tagacha element.
- `path`: `/api/v1/` yoki `/api/admin/v1/` (admin panel) bilan boshlanadigan yo'l, query bilan birga (`?page=2&limit=20`). To'liq URL (`https://...`) va batch manzilining o'zi qabul qilinmaydi. Admin panel uchun xuddi shu endpoint `/api/admin/v1/batch` da ham bor: [Panel batch](../admin-panel/batch.md).
- `id` (ixtiyoriy, 64 belgigacha): javobni topish uchun o'z belgingiz. Berilmasa, element tartib raqami (`"0"`, `"1"`, ...) qo'yiladi.
- Faqat GET. Yozuvchi so'rovlar (`POST`, `PATCH`, `DELETE`) batch'ga kirmaydi.

Javob (`200`, tartib so'rovdagidek):

```json
{
  "results": [
    {"id": "me", "status": 200, "body": {"id": "...", "username": "..."}},
    {"id": "unread", "status": 200, "body": {"count": 3}},
    {"id": "rooms", "status": 403, "body": {"success": false, "error": {"code": "permission_denied", "message": "...", "details": {}}}}
  ]
}
```

- `status`: ichki so'rovning HTTP kodi. `body`: o'sha endpoint alohida chaqirilganda qaytaradigan JSON (xato bo'lsa odatiy xato konverti).
- Bitta elementning xatosi qolganlariga ta'sir qilmaydi: butun batch `200` qaytadi, har elementning `status` ini alohida tekshiring.
- Ichki so'rovlar foydalanuvchining tokeni va `Accept-Language` sarlavhasi bilan bajariladi.
- Har ichki so'rov cheklovlar (throttle) hisobiga alohida kiradi.

## Qachon ishlatiladi

- Sahifa ochilishida bir-biriga bog'liq bo'lmagan GET'lar: masalan dashboard (profil + sanoqlar + so'nggi darslar), chat sahifasi (xonalar + o'qilmaganlar soni + kontaktlar).
- Ishlatilmaydi: fayl, rasm, video, PDF, yuklab olish manzillari (JSON emas; `400 not_json` qaytadi, ularni to'g'ridan-to'g'ri oling); bitta javob boshqasiga bog'liq bo'lsa (avval birinchisini oling); real vaqt yangilanishi (WebSocket bor).

Misol (TypeScript):

```ts
const { results } = await api.post('/api/v1/batch/', {
  requests: [
    { id: 'me', path: '/api/v1/auth/me/' },
    { id: 'unread', path: '/api/v1/notifications/unread-count/' },
  ],
});
const byId = Object.fromEntries(results.map((r) => [r.id, r]));
if (byId.me.status === 200) setMe(byId.me.body);
```

## `X-Client-Page` sarlavhasi

Har bir API so'roviga (batch ham) joriy sahifa nomini qo'shing: `X-Client-Page: teacher/chats`, `student/workspace/materials` kabi (64 belgigacha, bo'shliqsiz; ID va shaxsiy ma'lumot qo'ymang). Server qaysi sahifa nechta so'rov yuborayotganini shu bilan ko'radi va ortiqcha so'rovlarni topadi. Sarlavha ixtiyoriy, javobga ta'sir qilmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `requests` bo'sh yoki 20 tadan ko'p; `path` `/api/v1/` bilan boshlanmaydi, to'liq URL yoki batch'ning o'zi (`validation_error`) |
| 401 | Token yo'q yoki yaroqsiz |

Element ichidagi kodlar (`results[].status`): endpointning o'z kodlari, shuningdek `404 not_found` (bunday yo'l yo'q), `400 not_json` (manzil JSON qaytarmaydi), `500 server_error`.

## Bog'liq hujjatlar

- [Modul indeksi](README.md)
- [Xato formati](../../umumiy/xato-formati.md)
