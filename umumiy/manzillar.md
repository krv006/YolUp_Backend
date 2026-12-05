# Bazaviy manzillar

| Prefiks | Nima uchun | Uslub |
|---|---|---|
| `/api/v1/...` | Asosiy API (web va mobil) | snake_case, URL oxirida `/` **bor** |
| `/api/v1/admin/...` | Akkaunt va chat bo'yicha admin endpointlari | snake_case, oxirida `/` bor |
| `/api/admin/v1/...` | Admin panel ([admin panel](../api/admin-panel/README.md)) | camelCase, oxirida `/` **yo'q** |
| `/ws/...` | WebSocket ([websocket](../websocket/README.md)) | |

To'liq manzil: `https://<API_DOMENI>/api/v1/...`.

Holat tekshiruvi: `GET /api/health/` (hammaga). Sog'lom bo'lsa `200`, aks holda `503`.

Materiallardagi `board.pdf` yo'li ham `/` siz tugaydi ([material papkalari](../api/materials/papkalar.md)).

## Bog'liq hujjatlar

- [Holat tekshiruvi va OpenAPI](../api/tizim/holat-va-swagger.md)
- [Umumiy shartnoma indeksi](README.md)
