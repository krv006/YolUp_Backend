# Hammaning mikrofoni va kamerasini boshqarish

O'qituvchi uchun xona rejimi va ommaviy o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/live/lesson/<lesson_id>/media-mode/` | `room.token` | `open_mic`, `open_camera` |
| PATCH | `/api/v1/live/lesson/<lesson_id>/media-mode/` | `room.moderate` | `{open_mic?, open_camera?}` |
| POST | `/api/v1/live/mute-all/` | `room.moderate` | `{lesson_id, kind?: audio \| video, except?}` -> `{muted}` yoki `{camera_off}` |
| POST | `/api/v1/live/camera-off-all/` | `room.moderate` | `{lesson_id}` |

## Standart holat (2026-12-20)

Yangi darsda `open_camera: true`, `open_mic: false`. O'qituvchi `PATCH media-mode/ {open_camera: false}` bilan kameralarni yopadi, keyin kirganlarda ham kamera yoqilmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Jonli dars serveriga ulanib bo'lmadi (birozdan keyin qayta urining); `open_mic` yoki `open_camera` bool emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
