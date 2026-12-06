# Dars ichida guruh chati

Jonli dars paytida o'qituvchi va o'quvchilar guruh chatini meeting'dan chiqmasdan ishlatadi. Chat meeting ichidagi yon
panelda ochiladi. Unda oddiy chatdagi barcha imkoniyatlar ishlaydi: xabar yozish, fayl va rasm yuborish, fayl va rasmni
ochish, ovozli xabar, reaksiya, javob berish, tahrirlash, o'chirish, qadash.

## Qaysi chat

`POST /api/v1/live/token/` javobida yangi maydon bor:

| Maydon | Turi | Ma'nosi |
|---|---|---|
| `chat_room_id` | uuid yoki `null` | Dars kursining guruh chati. Odatda doim keladi. `null` faqat chatni topib bo'lmasa keladi: unda chat tugmasini yashiring. |

Bu chat oddiy chat ro'yxatidagi guruh chati bilan bir xil. Meeting'da yozilgan xabar guruh chatida ham ko'rinadi, guruh
chatidagi xabar meeting panelida ham ko'rinadi.

## Panel uchun endpointlar

Alohida endpoint yo'q. Oddiy chat API'si `chat_room_id` bilan ishlatiladi:

| Kerak | Qayerda |
|---|---|
| Xabarlar ro'yxati, sahifalash, o'qildi belgisi | [xabarlarni-oqish.md](../chat/xabarlarni-oqish.md) |
| Xabar, fayl, rasm, ovozli xabar yuborish | [xabar-yuborish.md](../chat/xabar-yuborish.md), [fayllar.md](../chat/fayllar.md) |
| Fayl va rasmni ochish yoki oldindan ko'rish | [fayl-korish.md](../chat/fayl-korish.md) |
| Reaksiya, tahrirlash, o'chirish, qadash, yo'naltirish | [reaksiyalar.md](../chat/reaksiyalar.md), [tahrirlash-va-ochirish.md](../chat/tahrirlash-va-ochirish.md), [qadalgan-xabarlar.md](../chat/qadalgan-xabarlar.md), [yonaltirish.md](../chat/yonaltirish.md) |
| Real vaqt (yangi xabar, yozmoqda, o'qildi) | `ws/chat/<chat_room_id>/?token=<access>`, [xonalar.md](../chat/xonalar.md) |

Ruxsatlar guruh chatidagi bilan bir xil: kurs o'qituvchisi va tasdiqlangan o'quvchilar. Darsga kira oladigan har kim chatni
ham ishlata oladi.

## Frontend oqimi

1. Token olingach `chat_room_id` saqlanadi. Meeting boshqaruv panelida "Chat" tugmasi ko'rsatiladi.
2. Tugma bosilganda yon panel ochiladi. Video yopilmaydi va xonadan chiqilmaydi. Panelda mavjud chat komponenti
   `chat_room_id` bilan ishlatiladi.
3. `ws/chat/<chat_room_id>/` meeting davomida ulanib turadi. Panel yopiq paytda yangi xabar kelsa, "Chat" tugmasida
   o'qilmagan xabarlar soni ko'rsatiladi.
4. Fayl yoki rasm ochilganda u meeting ustidagi ko'rish oynasida (modal yoki lightbox) ochiladi. Yangi sahifaga
   o'tilmaydi, aks holda dars uziladi.
5. Mobil ekranda panel pastdan chiqadigan oyna (bottom sheet) ko'rinishida bo'ladi.

## Bog'liq hujjatlar

- [Darsga ulanish](darsga-ulanish.md)
- [Chat moduli](../chat/README.md)
- [Modul indeksi](README.md)
