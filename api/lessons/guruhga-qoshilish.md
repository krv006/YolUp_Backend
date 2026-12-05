# Guruhga qo'shilish va taklif havolasi

Katalog, kod bilan qo'shilish, so'rovlarni tasdiqlash, taklif havolasi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/courses/catalog/` | `course.enroll` | Katalog |
| POST | `/api/v1/courses/join/` | `course.enroll` | `{code}` -> `{course_id, status: joined \| pending}` |
| GET | `/api/v1/courses/requests/` | `course.edit` | Qo'shilish so'rovlari |
| POST | `/api/v1/courses/requests/respond/` | `course.edit` | `{enrollment_id, action}` |
| GET, POST, DELETE | `/api/v1/courses/<id>/invite-link/` | `course.edit` (guruh o'qituvchisi) | POST `{require_approval?, expires_in_days?}` (eski havola bekor bo'ladi). Javob `{code, url, expires_at, require_approval}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Taklif havolasining muddati tugagan; `expires_in_days` 1-365 emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Kod orqali faqat o'quvchi qo'shiladi; so'rov avval rad etilgan; havolani yoki so'rovni faqat guruh o'qituvchisi boshqaradi |
| 404 | Havola topilmadi yoki bekor qilingan; so'rov topilmadi; `action` noto'g'ri (`approve` yoki `decline`) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
