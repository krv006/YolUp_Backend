# Demo o'qituvchi yaratish

Sinov muddatli o'qituvchi akkaunti ochish.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/admin/v1/demo-teachers` | `user.manage` | `{name (3+ belgi), subject (2+), phone, trialDays (1-90), source?: instagram \| telegram \| referral \| other, sendSms?}` -> `201`, o'qituvchi maydonlari, `smsSent` va `credentials`. `sendSms: true` bo'lsa kirish ma'lumotlari SMS bilan yuboriladi. Telefon band bo'lsa `409` |

## Maydonlar

`subject` 100 belgigacha, ism va familiya har biri 150 belgigacha; uzunroq bo'lsa `400` (2026-12-22).

`smsSent`: `true` — SMS yuborildi; `false` — akkaunt yaratildi, lekin SMS ketmadi (parol boshqa joyda ko'rinmaydi, adminga ogohlantirish ko'rsating); `null` — SMS so'ralmagan.

`credentials` (2026-12-06): `smsSent` `true` bo'lmasa — `{username, password}`, aks holda `null`. Parol faqat shu javobda va bir marta keladi (saqlanmaydi, log'ga yozilmaydi, javob `Cache-Control: no-store`). Oynani yopmasdan ko'rsating va nusxalash tugmasini bering. Birinchi kirishda o'qituvchidan parolni almashtirish so'raladi.

## Telefon

`phone` matn yoki son bo'lib kelishi mumkin (`"+998901112233"`, `998901112233`). Noto'g'ri tur yoki raqam `400`, `details.phone`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Ism, fan, telefon (`+998XXXXXXXXX`) yoki `trialDays` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 409 | `conflict`: telefon band |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
