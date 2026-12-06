# O'qituvchi sertifikatlari

O'qituvchi o'z sertifikatlarini yuklaydi, ko'radi va o'chiradi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/me/certificates/` | `certificate.manage` | O'qituvchi sertifikatlari |
| POST | `/api/v1/auth/me/certificates/` | `certificate.manage` | multipart `file, title, issuer, issued_year`. `file`: faqat PDF, PNG, JPG yoki WEBP, 10 MB gacha; fayl mazmuni kengaytmaga mos bo'lishi shart |
| DELETE | `/api/v1/auth/me/certificates/<id>/` | `certificate.manage` | |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `file`: ruxsat etilmagan tur, 10 MB dan katta yoki mazmuni kengaytmaga mos emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |
| 404 | Sertifikat topilmadi |

## Bog'liq hujjatlar

- [Admin: sertifikatlarni tekshirish](admin-sertifikatlar.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
