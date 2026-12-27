# Dars yozuvini ko'rish, o'chirish va ulashish

Yozuv holati, video oqimi, o'chirish va chatga yuborish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/<id>/recording/` | dars ishtirokchilari | Yozuv holati (quyida) |
| DELETE | `/api/v1/lessons/<id>/recording/` | dars o'qituvchisi | |
| GET | `/api/v1/lessons/<id>/recording/stream/?t=` | imzolangan havola | Video, `Range` qo'llab-quvvatlanadi (`206`) |
| POST | `/api/v1/lessons/<id>/recording/share/` | dars o'qituvchisi | `201 {ok, message_id}`: yozuvni chatga yuborish. Yozuv guruhda allaqachon bo'lsa yangi xabar yaratilmaydi, o'sha xabarning `message_id` si qaytadi |

## Yozuv holati

Yozuv holati asosiy maydonlari: `lesson_id, title, status, ready, post_to_chat, incomplete, missing_chunks, created_at, ended_at, error, stream_url, thumbnail_url` va statistika/doska maydonlari.

- `status: "merging"` bo'lsa bo'laklar birlashtirilmoqda (uzun darsda bir necha daqiqa): kuting va qayta so'rang. 20 daqiqadan ortiq qotib qolsa `failed` bo'ladi.
- Dars tugab, server yozuvi yakunlanayotganda ham `merging` keladi (2026-12-28). Ijro tugmasini faqat `ready: true` da ko'rsating.
- `status: "converting"` bo'lsa yozuv hali tayyorlanmoqda: `stream_url` `null`.
- `stream_url` imzolangan va muddatli (3 soat), to'g'ridan-to'g'ri `<video src>` ga qo'yiladi. Eskirsa `recording/` ni qayta so'rang.

- Telefonda yozilgan dars ham shu tartibda tayyorlanadi va hamma qurilmada ochiladigan MP4 bo'ladi (2026-12-22).
- `incomplete: true` (2026-12-24): yozuvning bir qismi serverga yetib kelmagan (yoki yakuniy fayl yig'ilgandan keyin kelgan). Video ochiladi, lekin to'liq emas: foydalanuvchiga buni ayting.
- `missing_chunks: {"video": 3, "audio": 4}` (2026-12-24): yetib kelmagan bo'laklar soni. Sessiya oxirida yo'qolgan (ulardan keyin hech narsa kelmagan) bo'laklar sanalmaydi.
- Serverga bitta ham bo'lak kelmagan bo'lsa `status: "failed"` va `error` da sababi keladi. Materiallar papkasida bunday darsda faqat doska PDF'i ko'rinadi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Ulashishda yozuv hali tayyor emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Ko'rish huquqi yo'q; o'chirish va ulashish faqat guruh o'qituvchisi; oqim havolasi yaroqsiz yoki eskirgan |
| 404 | Dars yoki yozuv topilmadi; yozuv yoki fayl hali tayyor emas |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
