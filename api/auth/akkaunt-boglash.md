# Akkauntlarni bog'lash va rol almashtirish

Bir odamning bir nechta rol-akkauntini bog'lash va ular orasida o'tish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/account-links/` | kirgan | `{username, password}` -> `201 {account, linked_accounts}` |
| DELETE | `/api/v1/auth/account-links/<account_id>/` | kirgan | Bog'langan akkauntni ajratish -> `200 {linked_accounts}`. Ajratilgandan keyin ikkalasi bir-biriga parolsiz o'ta olmaydi |
| POST | `/api/v1/auth/switch/<account_id>/` | kirgan | Bog'langan akkauntga o'tish -> `{access, refresh, user}`. Maqsad akkauntda ikki bosqichli himoya yoqilgan bo'lsa tokenlar o'rniga login'dagi kabi `{two_factor_required: true, challenge_token, ...}` keladi; kod `POST /auth/2fa/login/` bilan yuboriladi va tokenlar o'sha yerdan olinadi |
| POST | `/api/v1/auth/switch-role/` | kirgan | `{role}`. `409 account_exists`: shu rolda alohida akkaunt bor, `account-links/` bilan bog'lang |

## Bog'lanish qachon o'zi uziladi

Parol tiklanganda yoki o'zgartirilganda, ikki bosqichli himoya yoqilganda va "boshqa qurilmalardan chiqish" (`POST /auth/sessions/logout-others/`) bajarilganda, shu odamniki bo'lmagan (telefon raqami yoki tasdiqlangan emaili boshqa) bog'langan akkauntlar avtomatik ajratiladi. Bitta odamning o'z rol-akkauntlari bog'langan holda qoladi. Interfeys `me.linked_accounts` ni qayta so'rashi kifoya.

`switch-role/` ham 2FA yoqilgan akkauntga o'tishda `two_factor_required` qaytaradi.

## Interfeys

`me.available_roles` va `me.role_switch_blocked` rol almashtirish tugmasi holatini bildiradi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Noto'g'ri rol; allaqachon shu roldasiz; rol almashtirish uchun tasdiqlangan email yoki telefon kerak; login yoki parol noto'g'ri; akkauntni bog'lab bo'lmaydi yoki allaqachon bog'langan; `two_factor_enabled` |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Akkaunt sizga bog'lanmagan yoki faolsizlantirilgan; o'quvchi hisobidan boshqa rolga o'tib bo'lmaydi |
| 404 | Akkaunt topilmadi |
| 409 | `account_exists` |
| 429 | Juda ko'p so'rov yoki kod ([cheklovlar](../../umumiy/cheklovlar.md)) |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
