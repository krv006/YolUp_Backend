# 2026-12-16: kuzatuvchi — so'rov bildirishnomasi, birinchi email parolsiz, o'qituvchi chatlari

**Holat: hali main'da emas.**

## 1. Bog'lanish so'rovi o'quvchiga bildirishnoma bo'lib keladi

**Endpointlar:** `POST /api/v1/auth/links/request/`

**Nima o'zgardi:** kuzatuvchi so'rov yuborganda o'quvchiga bildirishnoma keladi. Avval kelmasdi.

**So'rov/javob farqi:** so'rov va javob o'zgarmadi. Yangi bildirishnoma turi: `kind: "link.request"`, `link_type: "link"`,
`data: {parent_id, link_id, name}`.

**Frontend nima qiladi:** bildirishnoma bosilganda tasdiqlash oynasiga o'tkazsin; "Kuzatuvchi so'rovlari" sahifasida
`GET /api/v1/auth/links/` dagi `status: "pending"` yozuvlarni ko'rsatsin.

## 2. Birinchi email qo'shishda parol so'ralmaydi

**Endpointlar:** `POST /api/v1/auth/me/email/request/`

**Nima o'zgardi:** tasdiqlangan emaili yo'q foydalanuvchidan joriy parol so'ralmaydi.

**So'rov/javob farqi:** `{email, password?}`. `password` faqat tasdiqlangan emailni almashtirishda kerak.

**Frontend nima qiladi:** "Emailingizni qo'shing va tasdiqlang" oynasidan "Joriy parol" maydonini olib tashlasin. Profilda
tasdiqlangan emailni almashtirishda maydon qoladi.

## 3. Kuzatuvchi chatlarida farzand o'qituvchilari

**Endpointlar:** `GET /api/v1/chat/rooms/`

**Nima o'zgardi:** bog'lanish tasdiqlanganda farzand o'qituvchilari bilan shaxsiy chat avtomatik ochiladi. Avval kuzatuvchi
so'rov yuborib, o'qituvchi qabul qilishi kerak edi.

**So'rov/javob farqi:** ro'yxatda xabarsiz, `direct_status: "active"` xonalar paydo bo'ladi (kuzatuvchi va o'qituvchi tomonda).

**Frontend nima qiladi:** bo'sh xonalarni ham ro'yxatda ko'rsatsin.

## Tegishli hujjatlar

- [Bog'lanish](../api/auth/ota-ona-boglanishi.md)
- [Email va telefon](../api/auth/email-va-telefon.md)
- [Shaxsiy chat](../api/chat/shaxsiy-chat.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
