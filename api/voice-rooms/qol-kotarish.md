# Qo'l ko'tarish

Qatnashchi qo'l ko'taradi, xona egasi ruxsat beradi yoki rad etadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/voice-rooms/<id>/raise-hand/` | xona egasi yoki guruh o'qituvchisi | Qo'l ko'targanlar |
| POST | `/api/v1/voice-rooms/<id>/raise-hand/` | `voice.join` | `201` |
| DELETE | `/api/v1/voice-rooms/<id>/raise-hand/` | `voice.join` | `204` |
| POST | `/api/v1/voice-rooms/<id>/raise-hand/<user_id>/allow/` | xona egasi yoki guruh o'qituvchisi | |
| POST | `/api/v1/voice-rooms/<id>/raise-hand/<user_id>/dismiss/` | xona egasi yoki guruh o'qituvchisi | |

`raise_hand` tartibida `allow` mikrofonni ochadi, `dismiss` yopadi: [gapirish tartibi](gapirish-tartibi.md).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Xona hozir jonli emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Xonaga kirish huquqi yo'q; boshqarish faqat xona egasiga; taklif bilan kiriladigan xonada so'rovi hali tasdiqlanmagan |
| 404 | Xona topilmadi yoki a'zo qo'l ko'tarmagan |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
