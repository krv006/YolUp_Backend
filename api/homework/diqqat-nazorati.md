# Vazifa bajarishda diqqat nazorati

Sahifadan chiqish va qaytish hodisalari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/homework/assignments/<id>/focus/` | `homework.submit` | `{kind: exit \| return}` |

## Natija

O'qituvchi topshiriq javobida `focus` maydonida ko'radi.

## Vaqt hisobi

Ilovadan chiqib turgan vaqt topshirish payti bilan tugaydi: topshirilgandan keyingi vaqt qo'shilmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `kind` `exit` yoki `return` emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruhga yozilmagansiz |
| 404 | Vazifa yoki guruh topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
