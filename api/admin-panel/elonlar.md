# E'lonlar

E'lon yuborish, qabul qiluvchi qidirish va o'qiganlar.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/announcements` | `user.manage` | `{items: [e'lon], activeUsers: {teachers, students}}` |
| POST | `/api/admin/v1/announcements` | `user.manage` | `{audience, text, title? (120 belgigacha)}` -> `201` e'lon |
| GET | `/api/admin/v1/announcements/recipients?q=&role=` | `user.manage` | Qabul qiluvchi qidirish -> `[foydalanuvchi]` (20 tagacha) |
| GET | `/api/admin/v1/announcements/<id>/readers` | `user.manage` | `{announcement, readers: [{user, readAt}]}` |

## Auditoriya (`audience`)

| `kind` | So'rovda | Kimga boradi |
|---|---|---|
| `all` | `{kind: "all"}` | Barcha faol o'quvchilar va tasdiqlangan o'qituvchilar |
| `teachers` | `{kind: "teachers"}` | Barcha tasdiqlangan o'qituvchilar (2026-12-06) |
| `students` | `{kind: "students"}` | Barcha faol o'quvchilar (2026-12-06) |
| `users` | `{kind: "users", userIds: ["<uuid>", ...]}` | Tanlangan bir nechta foydalanuvchi, bir martada 500 tagacha (2026-12-06) |
| `user` | `{kind: "user", userId: "<uuid>"}` | Bitta foydalanuvchi |

Bitta foydalanuvchiga yuborish uchun `users` ham ishlatilishi mumkin (ro'yxatda bitta id). `user` eski mijozlar uchun
qoldirilgan.

## Qabul qiluvchi qidirish

`q` — ism, familiya yoki username (`@` bilan ham bo'ladi). `role` ixtiyoriy: `teacher`, `student` yoki `parent` (`parent` doim bo'sh ro'yxat qaytaradi: e'lon auditoriyasida ota-onalar yo'q). Bo'sh bo'lsa,
hammasi qidiriladi. Natijada 20 tagacha foydalanuvchi qaytadi:
`{id, name, avatarUrl, username, role}`.

## E'lon elementi

```json
{
  "id": "<uuid>",
  "title": null,
  "audience": {"kind": "users", "users": [{"id": "<uuid>", "name": "Aziza Karimova", "avatarUrl": null, "username": "aziza", "role": "teacher"}]},
  "audienceSize": 2,
  "text": "Ertaga soat 14:00 da yig'ilish",
  "sentAt": "2026-12-06T12:00:00+05:00",
  "readCount": 1,
  "readAt": null
}
```

`audience` qaytishda quyidagi ko'rinishlardan birida keladi:

- `{kind: "all"}`, `{kind: "teachers"}` yoki `{kind: "students"}`;
- `{kind: "users", users: [...]}` — tanlanganlarning hammasi;
- `{kind: "user", user}` — bitta foydalanuvchi.

`readAt` faqat `user` turida to'ldiriladi. `audienceSize` — yuborilgan paytdagi qabul qiluvchilar soni.

Tarix qatori uchun matn namunalari:

- `teachers` — «O'qituvchilarga (N)»;
- `students` — «O'quvchilarga (N)»;
- `users` — «Aziza, Bobur va yana N kishi».

## Frontend: bir nechta foydalanuvchi tanlash

1. "Yangi xabar yuborish" kartasida variantlar: "Bitta yoki bir nechta foydalanuvchi", "Barcha o'qituvchilar", "Barcha
   o'quvchilar", "Hammaga".
2. Birinchi variantda qidiruv maydoni ko'p tanlovli bo'ladi. Har bir tanlangan foydalanuvchi chip sifatida qo'shiladi va ×
   bilan olib tashlanadi. Qidiruvda rol filtri (`role`) bo'lishi mumkin, masalan faqat o'qituvchilarni ko'rsatish.
3. Yuborishda `{kind: "users", userIds: [...]}` jo'natiladi.

## Matn uzunligi

E'lon matni 5000 belgidan uzun bo'lsa yuborilmaydi: `400`, `details.text`. Ilgari matn jim qirqilardi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Matn bo'sh; sarlavha 120 belgidan uzun; `audience.kind` noma'lum; `users` da ro'yxat bo'sh yoki 500 tadan ko'p; guruhda faol foydalanuvchi yo'q; `users` da topilmagan, faol bo'lmagan yoki noto'g'ri id — `error.details.userIds` da shu id'lar ro'yxati (takrorlangan id'lar bir marta hisoblanadi) |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Foydalanuvchi (`kind: user`) yoki e'lon topilmadi |

## Bog'liq hujjatlar

- [Qiymat chegaralari](../../umumiy/qiymat-chegaralari.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
