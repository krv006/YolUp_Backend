# Panel bildirishnomalari va menyu belgilari

Sidebar sonlari va admin bildirishnomalari.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/badges` | `user.manage` | `{pendingApplicants, openTickets, newComplaints}` |
| GET | `/api/admin/v1/notifications` | `user.manage` | `{items, unreadCount}` |
| POST | `/api/admin/v1/notifications/read` | `user.manage` | `{ids: [matn]}` -> `204` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `ids` matnlar ro'yxati emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
