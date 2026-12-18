# Yopiq guruh (katalogda ko'rinmaydigan)

O'qituvchi guruhni ochiq katalogdan yashirishi mumkin. Yopiq guruhga faqat taklif havolasi yoki o'qituvchi taklifi bilan qo'shilinadi.

## Maydon

`is_listed` (bool, standart `true`). `POST /api/v1/courses/` va `PATCH /api/v1/courses/<id>/` da yuboriladi, javobda qaytadi. Yuborilmasa o'zgarmaydi (multipart so'rovda ham `false` bo'lib ketmaydi).

## Qoidalar

| Holat | Natija |
|---|---|
| `GET /api/v1/courses/catalog/` | `is_listed: false` guruhlar ro'yxatda yo'q |
| `POST /api/v1/courses/<id>/enroll/` (o'quvchi yoki ota-ona), yopiq guruh | `403`: "Bu yopiq guruh: unga faqat taklif havolasi orqali qo'shilish mumkin." |
| O'qituvchi o'quvchini taklif qilgan bo'lsa, o'quvchi `enroll/` bilan taklifni qabul qiladi | ishlaydi (`200`) |
| Taklif havolasi (`POST /courses/join/`) | ishlaydi |
| O'qituvchi o'quvchini o'zi qo'shsa | ishlaydi |

## Frontend nima qiladi

Guruh sozlamalariga "Ochiq katalogda ko'rsatish" almashtirgichini qo'shing (`is_listed`). `403` kelsa `error.message` ni ko'rsating.

## Bog'liq hujjatlar

- [Guruhga qo'shilish](guruhga-qoshilish.md)
- [Guruhlar](guruhlar.md)
- [Modul indeksi](README.md)
