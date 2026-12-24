# 2026-12-06: kod xatida nusxalash boshqa sahifaga olib ketmaydi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. "Nusxalash" havola-tugmasi olib tashlandi

**Endpointlar:** email'ga kod yuboradigan hamma amallar (ro'yxatdan o'tish, kirish, parolni tiklash, email almashtirish).

**Nima o'zgardi:** xatdagi "Nusxalash" tugmasi kodni nusxalash uchun brauzerda alohida sahifani ochardi. Email ichida
JavaScript ishlamaydi, shuning uchun boshqa yo'l yo'q edi. Foydalanuvchi esa xatdan boshqa sahifaga olib ketilardi. Endi
nusxalash xatning o'zida:

- kodni bosib turish (kompyuterda ikki marta bosish) uni to'liq belgilaydi, keyin "Nusxalash" chiqadi;
- Gmail, iPhone Mail va Outlook mavzudagi (`123456 — YolUp tasdiqlash kodi`) koddan o'zining "Kodni nusxalash"
  tugmasini chiqaradi. Telefonda bu tugma bildirishnomaning o'zida ham bo'ladi.

**So'rov/javob farqi:** API o'zgarmadi. `GET /api/copy-code/` sahifasi oldin yuborilgan xatlardagi havolalar uchun
ishlab turibdi, yangi xatlarda u yo'q.

**Frontend nima qiladi:** hech narsa. Kod kiritish maydonida "joylash" (paste) va telefonning avtomatik kod taklifini
qo'llab-quvvatlash tavsiya etiladi: `autocomplete="one-time-code"`, `inputmode="numeric"`.

## Tegishli hujjatlar

- [CHANGELOG indeksi](../CHANGELOG.md)
