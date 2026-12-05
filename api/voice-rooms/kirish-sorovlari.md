# Yopiq xonaga kirish so'rovlari

Kirish so'rovi yuborish va unga javob berish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/voice-rooms/<id>/request-join/` | `voice.join` | `201`: kirish so'rovi |
| GET | `/api/v1/voice-rooms/<id>/requests/` | xona egasi yoki guruh o'qituvchisi | |
| POST | `/api/v1/voice-rooms/<id>/requests/<request_id>/approve/` | xona egasi yoki guruh o'qituvchisi | |
| POST | `/api/v1/voice-rooms/<id>/requests/<request_id>/deny/` | xona egasi yoki guruh o'qituvchisi | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Xona ochiq yoki yopilgan; xona egasi va o'qituvchiga so'rov kerak emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruh a'zosi emassiz; javob faqat xona egasi yoki guruh o'qituvchisidan |
| 404 | Xona yoki so'rov topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
