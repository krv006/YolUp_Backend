# Bitta o'quvchini ovozsiz qilish

O'qituvchi bitta o'quvchining mikrofonini (yoki kamerasini) o'chiradi va ruxsatini qaytarib oladi. Boshqalarga tegilmaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/mute/` | `room.moderate` | `{lesson_id, student_id, kind?: audio \| video}` -> `{muted}` |

## Maydonlar

- `kind`: standart `audio`; `video` — kamera o'chiriladi.
- `muted: false`: o'quvchi xonada yo'q yoki mikrofoni allaqachon o'chiq (ruxsatsiz).
- O'quvchiga doska WebSocket'ida `mic_revoked` (`camera_revoked`) keladi. Qayta yoqish uchun u yana so'rov yuboradi yoki "ochiq" rejim yoqiladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `student_id` noto'g'ri yoki o'qituvchining o'zi; jonli dars serveriga ulanib bo'lmadi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q; faqat guruh o'qituvchisi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Hammaning mikrofoni va kamerasini boshqarish](ommaviy-media-boshqaruvi.md)
- [Doska WebSocket](../../websocket/doska.md)
- [Modul indeksi](README.md)
