# Tizim holati va mijoz qurilmalari

Yuklama, tarix va foydalanuvchi qurilmalari.

Admin panel shartnomasi: maydonlar camelCase, URL oxirida `/` yo'q ([umumiy qoidalar](README.md)).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/admin/v1/system/health` | `user.manage` | Jumladan `activeConnections` |
| GET | `/api/admin/v1/system/server-history?hours=` | `user.manage` | Jumladan `uptimePercent` |
| GET | `/api/admin/v1/system/client-health?hours=` | `user.manage` | Jumladan `avgLatencyMs, videoResolution, micActive`; `packetLossPercent` hozircha `null` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
