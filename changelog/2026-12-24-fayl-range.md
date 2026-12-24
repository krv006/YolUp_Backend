# Fayllar `Range` so'rovini bajaradi (ovozli izoh to'xtab qolmaydi)

**Sana:** 2026-12-24
**Holat:** main

## Nima edi

Vazifaning ovozli izohi o'quvchida bir necha soniyadan keyin to'xtab qolardi: server `Range` so'rovini e'tiborsiz qoldirib,
butun faylni `200` bilan qaytarardi.

## Nima o'zgardi

Quyidagi manzillar `Range: bytes=a-b` yoki `bytes=a-` ga `206` va `Content-Range` qaytaradi, fayldan tashqari boshlanishga `416`:

- `homework/assignments/<id>/voice/`
- `homework/assignments/<id>/file/`
- `homework/submissions/<id>/file/`
- `materials/<id>/file/`
- `support/attachments/<id>/`

`Range` yubormaydigan mijozda hech narsa o'zgarmaydi.
