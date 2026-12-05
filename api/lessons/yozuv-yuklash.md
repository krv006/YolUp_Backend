# Dars yozuvini yuklash

O'qituvchi brauzeri video va audioni bo'lak-bo'lak yuklaydi va yozuvni chatga yuborish tanlovini saqlaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/lessons/<id>/recording/video/` | dars o'qituvchisi | multipart `chunk, started_at?, session?, index?` -> `204` |
| POST | `/api/v1/lessons/<id>/recording/video/finalize/` | dars o'qituvchisi | `204` |
| POST | `/api/v1/lessons/<id>/recording/audio/` | dars o'qituvchisi | multipart `chunk, started_at?, session?, index?` -> `204` |
| POST | `/api/v1/lessons/<id>/recording/audio/finalize/` | dars o'qituvchisi | `204` |
| GET, PATCH | `/api/v1/lessons/<id>/recording-choice/` | dars o'qituvchisi | PATCH `{post_recording: bool}`. Javob `{post_recording: true \| false \| null, decided}` (`null`: hali tanlanmagan) |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Bo'lak yuborilmagan yoki hajmi chegaradan katta; yakunlashda hech narsa yuklanmagan; `post_recording` bool emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Faqat dars o'qituvchisi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
