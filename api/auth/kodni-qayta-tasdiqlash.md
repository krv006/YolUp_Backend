# Tasdiqlash kodi: muddati va qayta yuborish

Ro'yxatdan o'tishda telefon yoki email kodi bilan ishlash qoidalari.

## Kod muddati

Kod **5 daqiqa** amal qiladi (avval 2 daqiqa edi). `.../request/` javobidagi `expires_in` endi `300`. Xatdagi "Kod N daqiqa amal qiladi" ham 5 daqiqa deydi. Kod yuborish oralig'i (`retry_after: 45`) va kunlik chegara o'zgarmadi.

## Javob yo'qolsa qayta tasdiqlash

`POST /api/v1/auth/register/email/verify/` va `POST /api/v1/auth/register/phone/verify/` endi idempotent. Kod to'g'ri tasdiqlangandan keyin 2 daqiqa ichida **aynan shu kod** qayta yuborilsa, xato o'rniga o'sha `email_token` / `phone_token` qaytadi. Zaif tarmoqda birinchi javob yo'qolgan bo'lsa, foydalanuvchi kod yangidan so'ramaydi.

- Boshqa (noto'g'ri) kod bilan baribir `400` qaytadi.
- Token baribir bir marta ishlatiladi: `POST /auth/register/` uni sarflaydi.
- 2 daqiqadan keyin eski kod `400` "Kod noto'g'ri yoki muddati o'tgan" beradi.

## Frontend nima qiladi

Tasdiqlash so'rovi vaqt tugashi yoki tarmoq xatosi bilan tugasa, foydalanuvchiga "Kodni qayta yuborish" ko'rsatmasdan, avval o'sha kod bilan so'rovni takrorlang.

## Bog'liq hujjatlar

- [Ro'yxatdan o'tish](royxatdan-otish.md)
- [Email va telefon](email-va-telefon.md)
- [Modul indeksi](README.md)
