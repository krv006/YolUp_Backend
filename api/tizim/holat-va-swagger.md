# Holat tekshiruvi va OpenAPI

Server holati, Swagger va sxema.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/health/` | hammaga | `200` yoki `503` |
| GET | `/api/schema/` | productionda standart holatda yopiq | OpenAPI sxemasi |
| GET | `/api/docs/` | productionda standart holatda yopiq | Swagger UI |

## Swagger

`/api/docs/` (Swagger UI) va `/api/schema/` productionda standart holatda **yopiq** (faqat xodimlar uchun). Lokal ishlab chiqish muhitida ochiq. Shuning uchun asosiy manba shu branchdagi hujjatlar.

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
