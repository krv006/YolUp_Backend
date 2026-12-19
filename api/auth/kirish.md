# Kirish (login)

Login yoki email va parol bilan kirish, ikki bosqichli himoyaning ikkinchi qadami.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/login/` | hammaga | `{username, password}` -> tokenlar yoki 2FA talabi |
| POST | `/api/v1/auth/2fa/login/` | hammaga | `{challenge_token, code}` -> `{access, refresh}` |

## So'rov va javob

`POST /api/v1/auth/login/`

```json
{ "username": "<login yoki tasdiqlangan email>", "password": "<parol>" }
```

Login doim kichik harfda saqlanadi, kirishda esa harf kattaligi farq qilmaydi: `kamron` akkauntiga `Kamron` yoki `KAMRON` deb ham kiriladi. Parolda harf kattaligi muhim.

Javob (200):

```json
{ "access": "...", "refresh": "...", "must_change_password": false }
```

`must_change_password: true` bo'lsa foydalanuvchini parol almashtirish oynasiga yo'naltiring (`POST /api/v1/auth/password/change/`).

Ikki bosqichli himoya yoqilgan akkauntda token o'rniga:

```json
{ "two_factor_required": true, "challenge_token": "...", "expires_in": 0, "retry_after": 0, "phone_hint": "..." }
```

So'ng `POST /api/v1/auth/2fa/login/` `{challenge_token, code}` yuboriladi, javob `{access, refresh}`.

Ketma-ket ko'p xato urinishda kirish `429` qaytaradi; bu javob oddiy `{"detail": "..."}` ko'rinishida (umumiy konvertda emas). Cheklov ikki xil: bitta qurilma/IP dan bitta loginga (10 ta xato, 10 daqiqa) va qaysi IP dan bo'lishidan qat'i nazar bitta loginga (20 ta xato, 15 daqiqa).

Mobil ilova login so'rovida `X-Device-Name: <qurilma modeli>` sarlavhasini yuborsa, kirish tarixi va seanslar ro'yxatida shu nom ko'rinadi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Email bir nechta akkauntga bog'langan (login bilan kiring); email hali tasdiqlanmagan; 2FA so'rovi eskirgan yoki kod noto'g'ri |
| 401 | Login yoki parol noto'g'ri |
| 429 | Ketma-ket ko'p xato urinish. Javob oddiy `{"detail": "..."}` ko'rinishida |

## Bog'liq hujjatlar

- [Google va Apple orqali kirish](ijtimoiy-kirish.md)
- [Tokenlar va chiqish](tokenlar-va-chiqish.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
