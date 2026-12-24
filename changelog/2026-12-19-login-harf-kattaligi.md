# 2026-12-19: login katta-kichik harfga bog'liq emas

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `Kamron` akkauntiga `kamron` deb ham kiriladi

**Endpointlar:** `POST /api/v1/auth/login/`, `POST /api/v1/auth/account-links/`, `POST /api/v1/auth/register/`,
`PATCH /api/v1/auth/me/`.

**Nima o'zgardi:** kirishda va akkaunt bog'lashda login harf kattaligidan qat'i nazar topiladi. Parol avvalgidek aniq yoziladi.
Mavjud loginlar o'zgarmaydi: javoblarda `username` ro'yxatdan o'tilgandagi ko'rinishida keladi.

**So'rov/javob farqi:** shakl o'zgarmadi. `Kamron` band bo'lsa, `kamron` bilan ro'yxatdan o'tish yoki loginni shunga
almashtirish endi `400` (`details.username`: "Bu login band.") qaytaradi.

**Frontend nima qiladi:** majburiy ish yo'q. Loginni yuborishdan oldin kichik harfga o'girish shart emas.

## Tegishli hujjatlar

- [Kirish](../api/auth/kirish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
