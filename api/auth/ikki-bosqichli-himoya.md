# Ikki bosqichli himoya (2FA)

SMS kodli ikkinchi bosqichni yoqish, tasdiqlash va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/2fa/` | kirgan | `{enabled}` |
| POST | `/api/v1/auth/2fa/enable/` | kirgan | `{password}` |
| POST | `/api/v1/auth/2fa/confirm/` | kirgan | `{code}` |
| POST | `/api/v1/auth/2fa/disable/` | kirgan | `{password}` |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Parol noto'g'ri; profilda telefon yo'q; allaqachon yoqilgan; kod noto'g'ri yoki muddati o'tgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 429 | Juda ko'p so'rov yoki kod ([cheklovlar](../../umumiy/cheklovlar.md)) |

## Bog'liq hujjatlar

- [Kirishdagi ikkinchi qadam](kirish.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
