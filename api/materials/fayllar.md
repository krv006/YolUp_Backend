# Material fayllari

Ro'yxat, yuklash, yuklab olish va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/materials/?course=&lesson=<id>\|general&kind=pdf\|doc\|audio\|video\|image\|other&search=` | kirgan (o'ziga ko'rinadigan guruhlar) | Fayllar, chatga yuborilganlari ham (`source: upload \| chat`) |
| POST | `/api/v1/materials/` | guruh o'qituvchisi | multipart `course, file, title, lesson?` |
| DELETE | `/api/v1/materials/<id>/` | guruh o'qituvchisi yoki admin | |
| GET | `/api/v1/materials/<id>/file/?inline=1` | guruhni ko'ra oladigan | |

## Material maydonlari

Material maydonlari: `id, course_id, course_title, lesson_id, title, name, size, kind, mime, url, source, uploaded_by, created_at`.

## Fayl nomi

`name` va yuklab olingan fayl nomi foydalanuvchi yuklagan asl nom bilan bir xil. Yozuv ro'yxatda bo'lib, fayli serverda qolmagan bo'lsa `/file/` `404` qaytaradi: "Fayl topilmadi" deb ko'rsating.

## "Umumiy" papka

**"Umumiy" papka** (darssiz fayllar va chatga yuborilgan fayllar) guruhni ko'ra oladigan hammaga ochiq. O'quvchi hammasini, ota-ona faqat yuklangan fayllarni ko'radi (chat fayllari unga yopiq). `general.available` endi doim `true`. O'zgarish: [CHANGELOG](../../changelog/2026-12-24-umumiy-papka-ochildi.md).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Fayl yo'q, turi yoki hajmi mos emas; dars bu guruhda yo'q |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Yuklash va o'chirish faqat guruh o'qituvchisi (o'chirish admin ham); ko'rish huquqi yo'q |
| 404 | Guruh yoki material topilmadi; fayl serverda qolmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
