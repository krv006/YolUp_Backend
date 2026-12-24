# 2026-12-16: kuzatuvchi — so'rov bildirishnomasi, birinchi email parolsiz, o'qituvchi chatlari

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Bog'lanish so'rovi o'quvchiga bildirishnoma bo'lib keladi

**Endpointlar:** `POST /api/v1/auth/links/request/`

**Nima o'zgardi:** kuzatuvchi so'rov yuborganda o'quvchiga bildirishnoma keladi. Avval kelmasdi.

**So'rov/javob farqi:** so'rov va javob o'zgarmadi. Yangi bildirishnoma turi: `kind: "link.request"`, `link_type: "link"`,
`data: {parent_id, link_id, name}`.

**Frontend nima qiladi:** bildirishnoma bosilganda tasdiqlash oynasiga o'tkazsin; "Kuzatuvchi so'rovlari" sahifasida
`GET /api/v1/auth/links/` dagi `status: "pending"` yozuvlarni ko'rsatsin.

## 2. Birinchi email qo'shishda parol so'ralmaydi

**Endpointlar:** `POST /api/v1/auth/me/email/request/`, `GET/PATCH /api/v1/auth/me/`

**Nima o'zgardi:** birinchi marta email qo'shayotgan foydalanuvchidan joriy parol so'ralmaydi. Email profil tahriri orqali
o'zgartirilmaydi.

**So'rov/javob farqi:** **Buzuvchi o'zgarish.** `auth/me/` javobida yangi `email_password_required` (bool). `PATCH auth/me/`
da boshqa `email` yuborilsa `400` ("Email faqat tasdiqlash kodi orqali o'zgartiriladi.").

**Frontend nima qiladi:** "Joriy parol" maydonini faqat `email_password_required: true` bo'lsa ko'rsatsin; emailni profil
formasidan `PATCH` bilan yubormasin, kod oqimidan foydalansin.

## 3. Kuzatuvchi chatlarida farzand o'qituvchilari

**Endpointlar:** `GET /api/v1/chat/rooms/`

**Nima o'zgardi:** bog'lanish tasdiqlanganda farzand o'qituvchilari bilan shaxsiy chat avtomatik ochiladi. Avval kuzatuvchi
so'rov yuborib, o'qituvchi qabul qilishi kerak edi.

**So'rov/javob farqi:** ro'yxatda xabarsiz, `direct_status: "active"` xonalar paydo bo'ladi (kuzatuvchi va o'qituvchi tomonda).

**Frontend nima qiladi:** bo'sh xonalarni ham ro'yxatda ko'rsatsin.

Bog'lanish bekor qilinsa yoki farzand guruhdan chiqsa, bu suhbatda ikkala tomonda ham `can_write: false` bo'ladi.

## Tegishli hujjatlar

- [Bog'lanish](../api/auth/ota-ona-boglanishi.md)
- [Email va telefon](../api/auth/email-va-telefon.md)
- [Shaxsiy chat](../api/chat/shaxsiy-chat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
