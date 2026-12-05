# Vazifa fayli, ovozi va matndagi rasm

Biriktirilgan faylni va ovozli vazifani olish, matn ichiga rasm yuklash.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/homework/assignments/<id>/file/` | `homework.view` | Vazifa fayli |
| GET | `/api/v1/homework/assignments/<id>/voice/` | `homework.view` | O'qituvchining ovozli vazifasi |
| POST | `/api/v1/homework/images/` | `homework.assign` | multipart `file` (PNG/JPG/WEBP/GIF, 5 MB gacha) -> `201 {id, url}`: vazifa matni ichidagi rasm |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Rasm formati yoki o'lchami mos emas; hajm chegaradan katta; soatlik yuklash chegarasi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faylni ko'rish yoki ovozni eshitish huquqi yo'q |
| 404 | Vazifa, fayl yoki ovoz topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
