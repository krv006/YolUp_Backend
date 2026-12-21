# Guruhga qo'shilish va taklif havolasi

Katalog, kod bilan qo'shilish, so'rovlarni tasdiqlash, taklif havolasi.

Yopiq guruh (`is_listed: false`) katalogda ko'rinmaydi va so'rov qabul qilmaydi: [yopiq guruh](yopiq-guruh.md).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/courses/catalog/?teacher=` | `course.enroll` | Ochiq guruhlar. `teacher` — o'qituvchi id'si yoki username'i (aniq mos). O'quvchiga `teacher` siz ro'yxat bo'sh qaytadi |
| POST | `/api/v1/courses/join/` | `course.enroll` | `{code}` -> `{course_id, status: joined \| pending}` |
| GET | `/api/v1/courses/requests/` | `course.edit` | Qo'shilish so'rovlari |
| POST | `/api/v1/courses/requests/respond/` | `course.edit` | `{enrollment_id, action}` |
| GET, POST, DELETE | `/api/v1/courses/<id>/invite-link/` | `course.edit` (guruh o'qituvchisi) | POST `{require_approval?, expires_in_days?}` (eski havola bekor bo'ladi). Javob `{code, url, expires_at, require_approval}` |

## Bildirishnomalar

| `kind` | Kimga | Qachon | `description` (namuna) |
|---|---|---|---|
| `member_joined` | O'qituvchiga | O'quvchi havola orqali qo'shildi yoki so'rov yubordi | `Ali «Algebra» guruhiga havola orqali qo'shildi.` |
| `enrollment.approved` | O'quvchiga | O'qituvchi so'rovni tasdiqladi | `«Algebra» guruhiga qo'shilish so'rovingiz tasdiqlandi.` |
| `enrollment.declined` | O'quvchiga | O'qituvchi so'rovni rad etdi | `«Algebra» guruhiga qo'shilish so'rovingiz rad etildi.` |

- Hammasida `link_type: "course"`, `link_id` — kurs id. `ws/notifications/` orqali real vaqtda, web push va mobil push bilan keladi.
- `enrollment.*` faqat holat haqiqatan o'zgarganda yuboriladi (takroriy tasdiqlash ikkinchi xabar bermaydi). `muted_kinds` hisobga olinadi.
- Frontend: `link_type: "course"` bildirishnomasi kelganda kurslar keshini va chat ro'yxatini qayta so'raydi, shunda tasdiqlangan guruh o'quvchida darhol ko'rinadi.

## Rad etilgan taklif va so'rov (2026-12-22)

- O'quvchi o'qituvchining taklifini rad etgan bo'lsa, o'qituvchi uni `respond` bilan tasdiqlay olmaydi (`400`). O'quvchi xohlasa taklif havolasi orqali o'zi qo'shiladi: bu oddiy yangi so'rov hisoblanadi.
- Guruhda bor o'quvchi eski so'rovga `decline` yuborib chiqarilmaydi (`400`): [a'zolar ro'yxatidan](guruh-oquvchilari.md) chiqaring.
- Kutilayotgan so'rovi bor o'quvchi tasdiq so'ramaydigan havoladan kirsa darhol qo'shiladi (`status: "joined"`).
- Yopilgan guruh so'rovlari `courses/requests/` da chiqmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Taklif havolasining muddati tugagan; `expires_in_days` 1-365 emas; taklifni o'quvchi rad etgan; o'quvchi allaqachon guruhda |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Kod orqali faqat o'quvchi qo'shiladi; so'rov avval rad etilgan; havolani yoki so'rovni faqat guruh o'qituvchisi boshqaradi |
| 404 | Havola topilmadi yoki bekor qilingan; so'rov topilmadi; `action` noto'g'ri (`approve` yoki `decline`) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
