# Foydalanuvchi qidirish

Login yoki ism bo'yicha odam qidirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/users/search/?q=&role=` | o'qituvchi, ota-ona, o'quvchi; boshqalar uchun `user.manage` | Kamida 2 belgi; qoidalar pastda |

## Qidiruv qoidasi (o'qituvchi, o'quvchi, ota-ona)

- **Login** bo'yicha: butun platformadan.
- **Ism va familiya** bo'yicha: faqat siz bilan ochiq yoki kutilayotgan 1:1 suhbati bor odamlar orasidan.
- `role` (ixtiyoriy): `teacher`, `student` yoki `parent`. Berilsa faqat shu roldagilar chiqadi, boshqa qiymatda `400`.
- Boshidagi `@` ixtiyoriy: `@krv006` va `krv006` bir xil natija beradi.
- Tartib: login aniq mos kelgan odam birinchi, keyin ism bo'yicha topilgan suhbatdoshlar, keyin qolgan login mosliklari (avval boshlanishi, keyin ichida). 20 tagacha.
- Kimga yozish mumkinligi `can_message` da qaytadi: `write` (darhol yozadi), `request` (avval so'rov), `none` (yozib bo'lmaydi). O'qituvchiga hamma natija `write`; istisno: spam chat va uni bloklagan o'qituvchi.

Natijada `phone` va `invite_code` faqat haqli ko'ruvchiga keladi, qolganlarga `null`: [qoida](../../umumiy/rollar-va-ruxsatlar.md).

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
