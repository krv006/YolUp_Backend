# 2026-12-24: darsni server o'zi yozadi (telefondan o'tkazilgan dars ham)

**Holat: deploy qilingan (2026-12-24).** **Server yozuvi 2026-12-24 da productionda yoqildi.**

Sinov darsida tekshirildi: yozuv holati `recording`, dars tugagach taxminan 1 daqiqada `completed`, fayl MP4, guruhga e'lon va o'quvchilarga bildirishnoma keldi. Yozuv o'qituvchi darsga kirgandan 30 soniyagacha keyin boshlanishi mumkin. Ovoz real qurilmada hali tasdiqlanmagan.

## 1. Server tomonda yozish

**Endpoint:** yangi endpoint yo'q. `GET /api/v1/lessons/<id>/recording/` va yozuv ro'yxatlari avvalgidek.

**Nima o'zgardi:** yoqilganda jonli darsni server o'zi yozadi. Dars qaysi qurilmadan (telefondagi ilova, planshet, kompyuter)
o'tkazilishi va o'qituvchi brauzeri yozib yuborishi muhim emas. Yozuvda hamma ishtirokchining ovozi va asosiy ekran bor: ekran
ulashilsa o'sha, bo'lmasa gapirayotgan odam. O'qituvchi darsdan chiqib qayta kirsa, qismlar bitta yozuvga qo'shiladi.

**So'rov/javob farqi:** yo'q. Faqat holatlar boshqacha keladi:

- dars davomida yozuv holati `recording`;
- dars tugagach bir necha daqiqada `completed`. Fayl darhol MP4 (H.264 + AAC), iOS ham ochadi, "MP4 tayyorlanmoqda" kutilmaydi;
- yozuv tayyor bo'lgach guruhga e'lon avvalgidek ketadi (o'qituvchi "guruhga yuborish"ni o'chirmagan bo'lsa).

**Frontend nima qiladi:**

- Hech narsa majburiy emas. Brauzer (va ilova) bo'laklarni yuklashni davom ettirsa, ular zaxira bo'lib qoladi: server yozuvi
  chiqmasa ishlatiladi.
- Telefondagi ilovada "Bu qurilmadan dars yozilmaydi" kabi ogohlantirish bo'lsa, server yozuvi yoqilgan e'londan keyin olib tashlang.
- Dars ichida "Yozilmoqda" (REC) belgisini yozuv holati `recording` bo'yicha ko'rsatish mumkin.

## Tegishli hujjatlar

- [Dars yozuvini yuklash](../api/lessons/yozuv-yuklash.md)
- [Dars yozuvini ko'rish](../api/lessons/yozuvni-korish.md)
