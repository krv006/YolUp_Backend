# 2026-12-05: chat fayllari filtrida `?type=`, email tasdiqlash kodi xati

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Chat fayllarida `?type=` ham qabul qilinadi

**Endpointlar:** `GET /api/v1/chat/rooms/<id>/attachments/`

**Nima o'zgardi:** `?type=file|media` endi `?kind=file|media` bilan bir xil ishlaydi. Ikkalasi berilsa, `kind` ustun.

**So'rov/javob farqi:** javob o'zgarmadi.

**Frontend nima qiladi:** hech narsa. Yangi kodda `kind` ishlating.

## 2. Email tasdiqlash kodi xati yangilandi

**Endpointlar:** email'ga kod yuboradigan hamma amallar; yangi sahifa `GET /api/copy-code/`.

**Nima o'zgardi:** xat HTML ko'rinishida (oddiy matnli varianti bilan) keladi, mavzu kod bilan boshlanadi. Xatdagi "Kodni nusxalash" tugmasi `<API_DOMENI>/api/copy-code/#<kod>` sahifasini ochadi va kod buferga nusxalanadi.

**So'rov/javob farqi:** API so'rov va javoblari o'zgarmadi.

**Frontend nima qiladi:** hech narsa.

## Tegishli hujjatlar

- [Chat fayllari](../api/chat/fayllar.md)
- [Email va telefon](../api/auth/email-va-telefon.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
