# 2026-12-28: dars yozuvi hamma joyda bir xil ko'rinadi

**Holat: main.**

## Endpoint

- `GET /api/v1/lessons/`, `GET /api/v1/lessons/<id>/`
- `GET /api/v1/materials/courses/`, `.../courses/<id>/lessons/`, `/api/v1/materials/lessons/<id>/`
- `GET /api/v1/lessons/<id>/recording/`

## Nima o'zgardi

Server yozgan dars tugagach yozuv sahifasi ochilar, Materiallarda esa yozuv chiqmasdi. Dars ro'yxatida yozuv borligini bildiradigan maydon ham yo'q edi. Endi hammasi bitta qoidadan foydalanadi.

## So'rov/javob farqi

Dars obyektida ikki yangi maydon:

| Maydon | Qiymat |
|---|---|
| `has_recording` | `true`: yozuv bor (o'quvchi va ota-onaga faqat tayyor bo'lsa) |
| `recording_status` | `recording`, `processing`, `ready`, `failed` yoki `null` |

- O'quvchi va ota-ona faqat `ready` yoki `null` ko'radi.
- Materiallarda o'qituvchi tayyorlanayotgan server yozuvini ham ko'radi: `has_recording: true`, papkada `status: "merging"`.
- Dars tugab, server yozuvi yakunlanayotganda `recording/` `recording` emas, `merging` qaytaradi.

## Frontend nima qiladi

- Darslar ro'yxati va dars sahifasida `has_recording` bo'yicha "Dars yozuvi" tugmasini ko'rsating.
- `processing`: "Yozuv tayyorlanmoqda". `failed`: "Dars yozilmadi" (faqat o'qituvchida).
- "Dars tugadi" bildirishnomasi darsga olib boradi (`link_type: "lesson"`), yozuvga emas: dars sahifasini oching, yozuv sahifasini `has_recording` `true` bo'lsa taklif qiling.
- Yozuv sahifasida ijro tugmasini faqat `ready: true` bo'lsa ko'rsating. Aks holda `status` bo'yicha matn chiqaring va `merging`/`converting` da vaqti-vaqti bilan qayta so'rang.

## Tegishli hujjatlar

- [Darslar](../api/lessons/darslar.md)
- [Dars yozuvini ko'rish](../api/lessons/yozuvni-korish.md)
- [Material papkalari](../api/materials/papkalar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
