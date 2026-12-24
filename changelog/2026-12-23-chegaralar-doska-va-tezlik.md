# 2026-12-23: chegaralar, doska ko'rinishi, ikki marta bosish, ro'yxatlar tezligi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## Buzuvchi o'zgarishlar

- **Materiallardagi doska** o'quvchi va ota-onada faqat jonli yoki tugagan darsda ko'rinadi. Boshlanmagan yoki bekor qilingan darsda `has_board: false`, `board.pdf` esa `403` ([papkalar](../api/materials/papkalar.md)).
- **Formula yechuvchi** faqat matematik yozuvni qabul qiladi, juda katta hisobni `400` bilan rad etadi, daqiqasiga 20 ta so'rov ([formula](../api/board/formula-va-davriy-jadval.md)).
- **Doskada yangi sahifa** faqat o'qituvchida: chizish ruxsati bor o'quvchi mavjud bo'lmagan sahifaga chizsa `400` ([sahifalar](../api/board/sahifalar.md)).
- **WebSocket chat:** daqiqasiga 120 tadan ko'p xabar saqlanmaydi, `error` keladi ([chat](../websocket/chat.md)).
- **Noto'g'ri parol** ko'p kiritilsa `429`: bitta akkauntga 20 ta, joriy parolga 10 ta / 15 daqiqa ([cheklovlar](../umumiy/cheklovlar.md)).
- **Web push `endpoint`** ochiq `https` manzili bo'lishi kerak, aks holda `400` ([web push](../api/notifications/web-push.md)).

## Tuzatilganlar (so'rov va javob shakli o'zgarmadi)

- Xabar uzatishda bitta xabar rad etilsa hech biri uzatilmaydi ([yo'naltirish](../api/chat/yonaltirish.md)).
- Darsni ikki marta yakunlash doska PDF'ini va xabarlarni takrorlamaydi. Doskani qayta yuborish uchun "chatga yuborish" tugmasi qoladi.
- Takroriy jadval tugmasi ikki marta bosilsa bitta seriya yaratiladi; seriyani ikki joydan bekor qilish bitta xabar beradi.
- Rol almashtirishni ikki marta bosish bitta akkaunt ochadi.
- Arxivlangan guruhga dars, davomat va vazifa muddati eslatmalari bormaydi; guruhdan chiqqan odamning shaxsiy eslatmasi yuborilmaydi.
- Qidiruv va doskaga buzuq qiymat yuborilsa `500` o'rniga `400`.

## Tezlik

Uy vazifasi, test va chat ro'yxatlari, vazifa tafsiloti va o'quvchi hisoboti sezilarli tezlashdi (yozuv ko'paygani bilan bazaga so'rov ko'paymaydi). Javoblar o'zgarmadi.

Xuddi shunday tezlashgan: ota-onaning ball tarixi (`analytics/child/<id>/scores/`) va farzandlar statistikasi (`analytics/children/summary/`), imtihonlar ro'yxati (o'quvchi va ota-ona) hamda paneldagi o'qituvchi obunasi (`admin/v1/teachers/<id>/subscription`). Javoblar o'zgarmadi.

**Frontend nima qiladi:**

- `has_board: false` bo'lsa doska tugmasini yashiring; `board.pdf` dagi `403` matnini ko'rsating.
- `429` da `retry_after` soniyasini kuting.
- WebSocket `error` kelsa yuborilmagan matnni maydonda saqlang.
- O'quvchi ekranida "yangi sahifa" tugmasi bo'lmasin.
