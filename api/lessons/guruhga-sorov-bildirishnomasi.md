# Guruhga yozilish so'rovi: o'qituvchiga bildirishnoma

O'quvchi (yoki uning ota-onasi) katalogdan guruhga so'rov yuborganda guruh o'qituvchisiga bildirishnoma boradi. So'rov `GET /api/v1/courses/requests/` ro'yxatida ham ko'rinadi.

## Qachon yuboriladi

`POST /api/v1/courses/<id>/enroll/` yangi `pending` yozuv yaratganda yoki avval rad etilgan o'quvchi qayta so'raganda. Takroriy bosish (yozuv allaqachon `pending`) ikkinchi xabar yubormaydi. O'qituvchi o'zi o'quvchi qo'shsa, o'qituvchiga xabar bormaydi. Havola orqali kelgan so'rov uchun avvalgidek `member_joined` yuboriladi.

## Bildirishnoma

| `kind` | `description` (namuna) | `link_type` | `link_id` |
|---|---|---|---|
| `enrollment.requested` | `ali_01 «Matematika» guruhiga qo'shilish so'rovini yubordi.` | `course` | guruh id |

Ota-ona orqali kelgan bo'lsa matn oxirida ` (ota-onasi orqali)` qo'shiladi.

## Frontend nima qiladi

1. `enrollment.requested` kelganda "Qo'shilish so'rovlari" belgisini yangilang.
2. Xabarga bosilsa `GET /api/v1/courses/requests/` ni ochib, so'rovni `POST /api/v1/courses/requests/respond/` bilan tasdiqlang yoki rad eting.

## Bog'liq hujjatlar

- [Guruhga qo'shilish](guruhga-qoshilish.md)
- [Modul indeksi](README.md)
