# Qurilma holati hisoboti

Mijoz dars davomida qurilma va video sifati ko'rsatkichlarini yuboradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/lesson/<lesson_id>/client-health/` | `room.token` | Qurilma holati hisoboti (quyida) -> `201 {id}` |

## So'rov maydonlari

`client-health` maydonlari (hammasi ixtiyoriy): `cpu_constrained, hardware_concurrency, device_memory, connection_quality, page_visible, events, tracks: [{source, fps, width, height, target_bitrate, bitrate, quality_limitation_reason, packets_lost, jitter, rtt}]`.

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Dars topilmadi |
| 429 | Hisobot juda tez-tez yuborilgan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
