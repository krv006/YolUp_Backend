# Material papkalari

Guruh va dars bo'yicha papka tuzilmasi, doska PDF'i.

Darslar ro'yxatidagi har darsda va `.../lessons/<id>/` dagi `lesson` obyektida `number` (tartib raqami) bor: [dars raqami](../lessons/dars-raqami-va-holat-belgilari.md).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/materials/courses/` | kirgan | Guruh papkalari: `[{id, title, kind, subject, file_count, recording_count, board_count}]` |
| GET | `/api/v1/materials/courses/<course_id>/lessons/?month=YYYY-MM` | guruhni ko'ra oladigan | `{months [{month, year, label, lesson_count, video_count, file_count}], course, general {available, file_count}, lessons [{id, title, starts_at, status, file_count, upload_count, has_recording, has_board}]}` |
| GET | `/api/v1/materials/lessons/<lesson_id>/` | guruhni ko'ra oladigan | Dars papkasi: fayllar, yozuv, doska PDF'i |
| GET | `/api/v1/materials/lessons/<lesson_id>/board.pdf` | guruhni ko'ra oladigan | Oxirida `/` yo'q |

## Oyma-oy

`months` hamma oylar xulosasi (Toshkent vaqti), kurs boshlangan oydan oxirigacha: **eskidan yangiga**. `lessons` ham `starts_at` bo'yicha eskidan yangiga. 2026-12-22 gacha tartib teskari edi, ro'yxatni ilovada qayta aylantirmang.

`label` ekranga tayyor nom: "Dekabr 2026", "Yanvar 2027" (til `Accept-Language` bo'yicha). `year` alohida son bo'lib ham keladi.

 `?month=2026-12` berilsa `lessons` faqat shu oyniki, `months` esa hamma oyni ko'rsataveradi. `month` berilmasa `lessons` hamma darsni qaytaradi. Noto'g'ri `month` uchun `400`.

## "Umumiy" papka

**"Umumiy" papka** (darssiz fayllar va chatga yuborilgan fayllar) guruhni ko'ra oladigan hammaga ochiq. O'quvchi hammasini, ota-ona faqat yuklangan fayllarni ko'radi (chat fayllari unga yopiq). `general.available` endi doim `true`. O'zgarish: [CHANGELOG](../../changelog/2026-12-24-umumiy-papka-ochildi.md).

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Materiallarni ko'rish huquqi yo'q |
| 404 | Guruh yoki dars topilmadi; doska bo'sh (PDF yo'q) |

## Doska qachon ko'rinadi (2026-12-23, buzuvchi)

O'quvchi va ota-ona doskani faqat **jonli yoki tugagan** darsda ko'radi. Boshlanmagan yoki bekor qilingan darsda `has_board: false`, `board_count` sanalmaydi, `board.pdf` esa `403` ("Dars hali boshlanmagan." yoki "Dars bekor qilingan."). Jonli darsdan chetlatilgan o'quvchi dars tugaguncha ko'rmaydi (`403`). O'qituvchi va admin uchun o'zgarish yo'q. Bu doskaning o'z qoidasi bilan bir xil.

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
