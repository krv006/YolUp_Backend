# Darsni yakunlash va bekor qilish

O'qituvchi darsni tugatadi yoki bekor qiladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/lessons/<id>/finish/` | `lesson.finish` | `{recording_title?, post_recording?}` |
| POST | `/api/v1/lessons/<id>/cancel/?scope=` | `lesson.cancel` | Javobda `cancelled_count` ham keladi |

## Eslatma

Dars tugaganda o'qituvchiga `kind: "lesson.finished"` bildirishnomasi keladi (faqat ilova ichida).

## Avtomatik yakunlash (2026-12-24)

Yakunlanmay qolgan jonli dars o'qituvchi oxirgi marta kirganidan `duration_min + 30` daqiqada, lekin birinchi boshlanishdan `duration_min + 60` daqiqadan kech bo'lmay yopiladi. Cho'zish uchun [darsni uzaytirish](darsni-uzaytirish.md) ishlatiladi.

Avtomatik yakunlangan darsning yozuvi guruh chatiga faqat o'qituvchi oldindan "yuborilsin" degan bo'lsa tushadi, aks holda faqat Materiallarda qoladi (2026-12-26).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Faqat rejalashtirilgan darsni bekor qilish mumkin; `scope` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi |
| 404 | Dars topilmadi |

## Qayta yakunlash (2026-12-23)

Allaqachon yakunlangan darsni qayta yakunlash xato bermaydi, lekin doska PDF'i chatga ikkinchi marta tushmaydi va xabarlar takrorlanmaydi. PDF ni qayta yuborish uchun [doskani chatga yuborish](../board/pdf-va-chatga-yuborish.md) ishlatiladi.

## Bog'liq hujjatlar

- [Yozuvni yuklash](yozuv-yuklash.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
