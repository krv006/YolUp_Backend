# 2026-12-24: xato kuzatuvi, `X-Request-ID` va Sentry sarlavhalari

**Holat: deploy qilingan (2026-12-24).**

## Nima o'zgardi

- Backend xatolari endi Sentry'ga yuboriladigan qilib ulandi (server sozlamasi yoqilgach ishlaydi).
- Mijoz yuborgan `X-Request-ID` backenddagi xato hisobotiga `request_id` tegi bo'lib biriktiriladi.
- CORS'da `sentry-trace` va `baggage` sarlavhalariga ruxsat berildi.

## Endpointlar

Hammasi: yangi endpoint yo'q.

## So'rov va javob farqi

Yo'q. Javob formati, holat kodlari va xato matnlari o'zgarmadi.

## Frontend nima qiladi

Majburiy ish yo'q. Tavsiya: har so'rovga `X-Request-ID` qo'shing va o'z xato hisobotingizda ham shu qiymatni saqlang. Batafsil: [xato kuzatuvi](../umumiy/xato-kuzatuvi.md).
