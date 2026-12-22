# Kirish tarixi

O'z kirishlari yoki farzandning kirishlari; ota-ona qurilmani tanib qo'yadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/logins/` | kirgan | `?student=&device=phone\|tablet\|computer&group=device&from=&to=&page=&page_size=`. `page` berilmasa massiv (ko'pi bilan 50) |
| POST | `/api/v1/auth/logins/<id>/recognize/` | `link.view` | Ota-ona: "Bu farzandim" |

## Qurilma bo'yicha guruhlash

`group=device` bilan har qurilma bitta qator: `device, browser, os, device_type, last_login_at, first_login_at, login_count, last_ip, location, country, session_active, is_current, last_login_id, last_seen_at`. Qurilmalar oxirgi faollik (`last_seen_at`) bo'yicha tartiblangan. Farzand uchun (`student=`) `analytics` roziligi o'chirilgan bo'lsa `403 consent_required`.

`session_active` hamma kirish turida to'ldiriladi: parol, Google, Apple, SMS kod (2FA) va ro'yxatdan o'tish. 2026-12-23 dan oldingi yozuvlarda `null` bo'lishi mumkin.

Mobil ilova login so'rovida `X-Device-Name: <qurilma modeli>` sarlavhasini yuborsa, qurilma shu nom bilan ko'rinadi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `device` yoki `group` qiymati noto'g'ri; sahifa raqami son emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); `consent_required`: farzand uchun rozilik o'chirilgan |
| 404 | Kirish yozuvi topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
