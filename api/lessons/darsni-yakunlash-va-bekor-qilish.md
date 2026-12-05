# Darsni yakunlash va bekor qilish

O'qituvchi darsni tugatadi yoki bekor qiladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/lessons/<id>/finish/` | `lesson.finish` | `{recording_title?, post_recording?}` |
| POST | `/api/v1/lessons/<id>/cancel/?scope=` | `lesson.cancel` | Javobda `cancelled_count` ham keladi |

## Eslatma

Dars tugaganda o'qituvchiga `kind: "lesson.finished"` bildirishnomasi keladi (faqat ilova ichida).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Faqat rejalashtirilgan darsni bekor qilish mumkin; `scope` noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Faqat guruh o'qituvchisi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Yozuvni yuklash](yozuv-yuklash.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
