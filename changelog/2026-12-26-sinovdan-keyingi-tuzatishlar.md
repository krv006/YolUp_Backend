# Sinovdan keyingi to'rt tuzatish

**Sana:** 2026-12-26
**Holat:** main

So'rov va javob shakllari o'zgarmadi, mijozda o'zgarish talab qilinmaydi.

1. **Avtomatik yakunlangan dars yozuvi.** Guruh chatiga faqat o'qituvchi oldindan "yuborilsin" degan bo'lsa tushadi. Tanlov qilinmagan bo'lsa yozuv faqat Materiallarda qoladi. Qo'lda yakunlash o'zgarmagan.
2. **Topshirish bildirishnomasi.** `homework_submitted` endi faqat ilova ichida (ro'yxat va WebSocket), push va email yo'q. Push baholash kerak bo'lganda bir marta keladi (`homework_pending_review`).
3. **"N kishi darsda".** `GET /api/v1/live/lesson/<id>/presence/` o'qituvchini faqat u xonada bo'lsa sanaydi. `count: 0` mumkin.
4. **O'chirilgan guruh.** Uning testlari va imtihonlari o'qituvchi ro'yxatlarida, topshirishlari "tekshiruv kutmoqda" sonlarida ko'rinmaydi.
