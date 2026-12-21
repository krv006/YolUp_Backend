# Mikrofon, kamera va ekran ruxsati

O'quvchi so'rov yuboradi, o'qituvchi ruxsat beradi yoki rad etadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/request-mic/` | `room.token` | `{lesson_id}` |
| POST | `/api/v1/live/request-camera/` | `room.token` | `{lesson_id}` |
| DELETE | `/api/v1/live/lesson/<lesson_id>/mic-request/` | `room.token` | O'z so'rovini bekor qilish, `204` |
| DELETE | `/api/v1/live/lesson/<lesson_id>/camera-request/` | `room.token` | `204` |
| POST | `/api/v1/live/grant-mic/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/deny-mic/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/grant-camera/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/deny-camera/` | `room.moderate` | `{lesson_id, student_id}` |
| POST | `/api/v1/live/allow-share/` | `room.moderate` | `{lesson_id, identity}`: ekran ulashishga ruxsat |
| POST | `/api/v1/live/release-media/` | `room.token` | `{lesson_id, kind: microphone \| camera \| screen}` -> `{revoked, open}` |

## Qoidalar (2026-12-22)

- Mikrofon va kamera so'rovi faqat **jonli** darsda va faqat shu guruhning darsdan chetlatilmagan o'quvchisidan qabul qilinadi.
- O'qituvchi ruxsat berganda o'quvchi xonada bo'lmasa `400`: "O'quvchi hozir dars xonasida emas yoki jonli dars serveri javob bermadi." Matnni o'qituvchiga ko'rsating va so'rovni ro'yxatda qoldiring.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Jonli dars serveriga ulanib bo'lmadi (birozdan keyin qayta urining); `kind` qiymati noto'g'ri; dars jonli emas; o'quvchi dars xonasida emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Darsga kirish huquqi yo'q; ruxsatni faqat guruh o'qituvchisi beradi; o'quvchi darsdan chetlatilgan |
| 404 | Dars yoki o'quvchi topilmadi |

## Bog'liq hujjatlar

- [Doska WebSocket hodisalari](../../websocket/doska.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
