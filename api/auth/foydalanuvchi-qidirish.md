# Foydalanuvchi qidirish

Login yoki ism bo'yicha odam qidirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/users/search/?q=` | o'qituvchi, ota-ona, o'quvchi; boshqalar uchun `user.manage` | Kamida 2 belgi; qoidalar pastda |

## Qidiruv qoidasi (o'qituvchi, o'quvchi, ota-ona)

- `q` `@` bilan boshlansa — butun platformadan **login** bo'yicha (avval aniq mos, keyin boshlanishi, keyin ichida), 20 tagacha.
- Aks holda — faqat ochiq yoki kutilayotgan 1:1 suhbati bor odamlar orasidan **ism va familiya** bo'yicha.
- Kimga yozish mumkinligi `can_message` da qaytadi.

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
