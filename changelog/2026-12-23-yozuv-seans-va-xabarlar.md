# 2026-12-23: yozuv holati, kirish tarixi, takroriy xabarlar va mobil ilova sinovi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yozuv `merging` holatida qoladi

**Endpoint:** `GET /api/v1/lessons/<id>/recording/`

**Nima o'zgardi:** yozuv birlashtirilayotganda sahifani ochish uni `failed` ga o'tkazmaydi. Uzun darsda birlashtirish bir necha daqiqa oladi.

**So'rov/javob farqi:** ilgari dars tugaganidan 3 daqiqa o'tib `failed` kelishi mumkin edi. Endi birlashtirish 20 daqiqadan ortiq qotib qolsagina `failed` keladi.

**Frontend nima qiladi:** `merging` da "Yozuv tayyorlanmoqda" deb ko'rsating va vaqti-vaqti bilan qayta so'rang.

## 2. Kirish tarixida seans hamma kirish turida bor

**Endpointlar:** `GET /api/v1/auth/logins/`, `GET /api/v1/auth/logins/?group=device`, farzand kirishlari ro'yxati

**Nima o'zgardi:** Google, Apple, SMS kodli (2FA) kirish va ro'yxatdan o'tishda ham `session_id` va `session_active` to'ldiriladi. Ilgari ular `null` edi va hozir ishlatilayotgan qurilma "faol emas" ko'rinardi.

**Frontend nima qiladi:** hech narsa. Eski yozuvlarda `null` qolishi mumkin.

## 3. Hech narsa o'zgarmasa xabar qayta kelmaydi

**Nima o'zgardi:** o'qituvchi uy vazifasi natijasini o'zgartirmasdan qayta saqlasa, "natijasi yangilandi" xabari ikkinchi marta yuborilmaydi. O'qituvchini va sertifikatni qayta tasdiqlashda ham shunday.

**Frontend nima qiladi:** hech narsa.

## 4. AI test navbati

**Nima o'zgardi:** `standard` berilgan testlar xizmati band bo'lsa, oddiy AI testlar uni kutib qolmaydi. Xizmat vaqtincha band bo'lsa ish `failed` emas, `queued` da qoladi va o'zi qayta uriniladi.

**Frontend nima qiladi:** hech narsa.

## 5. Mobil ilovani 0.1.6 sinovidan topilganlar

Android emulatorda shu backend bilan tekshirildi. Tuzatish ilova tomonda:

- **Dars yozuvi serverga yuborilmayapti.** Ikki sinov darsida `recording/video/` va `recording/audio/` ga bitta ham so'rov kelmadi, ilova esa o'qituvchiga dars yozilayotganini aytadi. Backend tomoni tekshirilgan: Android'da yozilgan MP4 va M4A bo'laklari qabul qilindi, birlashdi va o'quvchida ochildi. Tartib: [Dars yozuvini yuklash](../api/lessons/yozuv-yuklash.md).
- **"1 / 4 o'quvchi qo'shildi" noto'g'ri.** `presence/` dagi `count` ga o'qituvchi ham kiradi. O'quvchilar soni uchun darsdagi `joined_count` ni oling.
- **Butun ekranni ulashgandan keyin** ilova qayta ulanib, darsdan chiqib ketdi. Sababi aniqlanmagan.

## Tegishli hujjatlar

- [Dars yozuvini yuklash](../api/lessons/yozuv-yuklash.md)
- [Darsga ulanish](../api/live/darsga-ulanish.md)
- [Kirish tarixi](../api/auth/kirish-tarixi.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
