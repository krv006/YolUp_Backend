# 2026-12-06: o'qituvchi taklifi, bog'langan akkauntlar, telefon va email almashtirish, boshqa qoidalar

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

Bir nechta ruxsat va akkaunt qoidasi kuchaytirildi. Quyida mijoz ko'radigan hamma o'zgarishlar. **Buzuvchi o'zgarishlar** — 1, 3, 4.

## 1. O'qituvchi qo'shgan o'quvchi — taklif (buzuvchi)

**Endpointlar:** `POST /api/v1/courses/<id>/enroll/`, yangi `GET /api/v1/courses/invitations/`, `POST /api/v1/courses/invitations/respond/`.

**Nima o'zgardi:** o'qituvchi notanish o'quvchini guruhga qo'shsa, natija endi darhol `approved` emas, balki taklif: `status: "pending"`, `invited: true`. O'quvchi yoki tasdiqlangan ota-onasi qabul qilgach `approved` bo'ladi. O'qituvchining boshqa guruhidagi o'quvchi, o'zi so'rov yuborgan o'quvchi va o'qituvchi o'zi yaratgan hisob avvalgidek darhol qo'shiladi.

**So'rov/javob farqi:** enrollment javobida yangi `invited`, `invited_by` maydonlari; yangi bildirishnomalar `enrollment.invited`, `enrollment.invitation_accepted`, `enrollment.invitation_declined`.

**Frontend nima qiladi:**
- O'qituvchi: `invited: true` bo'lsa "Taklif yuborildi, o'quvchi javobini kutyapti" ko'rsatish.
- O'quvchi va ota-ona: takliflar ro'yxati (`GET /courses/invitations/`), "Qabul qilish" / "Rad etish" tugmalari; `link_type: "enrollment_invitation"` bildirishnomasi shu ekranni ochadi.

Batafsil: [O'qituvchi taklifi](../api/lessons/oqituvchi-taklifi.md).

## 2. Bog'langan akkauntlarni ajratish

**Endpointlar:** yangi `DELETE /api/v1/auth/account-links/<id>/` -> `{linked_accounts}`.

**Nima o'zgardi:** foydalanuvchi bog'langan rol-akkauntini o'zi ajrata oladi. Parol tiklanganda yoki o'zgartirilganda, ikki bosqichli himoya yoqilganda va "boshqa qurilmalardan chiqish"da shu odamniki bo'lmagan (telefoni/emaili boshqa) bog'langan akkauntlar avtomatik ajratiladi.

**Frontend nima qiladi:** "Bog'langan akkauntlar" ro'yxatida har birining yonida "Ajratish" tugmasi (tasdiqlash oynasi bilan). Yuqoridagi amallardan keyin `me` ni qayta so'rash.

Batafsil: [Akkauntlarni bog'lash](../api/auth/akkaunt-boglash.md).

## 3. 2FA yoqilgan akkauntga o'tish kod so'raydi (buzuvchi)

**Endpointlar:** `POST /api/v1/auth/switch/<id>/`, `POST /api/v1/auth/switch-role/`.

**Nima o'zgardi:** maqsad akkauntda ikki bosqichli himoya yoqilgan bo'lsa, javobda tokenlar o'rniga login'dagi kabi `{two_factor_required: true, challenge_token, expires_in, retry_after, phone_hint}` keladi.

**Frontend nima qiladi:** login'dagi 2FA oynasini qayta ishlatish: kod `POST /auth/2fa/login/ {challenge_token, code}` ga yuboriladi, tokenlar o'sha javobdan olinadi.

## 4. Telefon va emailni almashtirish joriy parol bilan (buzuvchi)

**Endpointlar:** `POST /api/v1/auth/me/phone/request/`, `POST /api/v1/auth/me/email/request/`, `PATCH /api/v1/auth/me/`, `POST /api/v1/auth/password/reset/request/`.

**Nima o'zgardi:**
- `me/phone/request/` va `me/email/request/` endi `password` (joriy parol) talab qiladi; yo'q yoki noto'g'ri bo'lsa `400`, `details.password`. Paroli yo'q (Google/Apple) akkauntda talab qilinmaydi.
- `PATCH /auth/me/` dagi `phone` endi faqat o'qish uchun: yuborilsa e'tiborsiz qoladi. Raqam faqat SMS kod bilan almashtiriladi.
- Parolni SMS bilan tiklash faqat tasdiqlangan raqam (`phone_verified: true`) bo'yicha; aks holda `404`.
- Yangi xato: `400 sms_blocked` — bu raqamga SMS yuborilmaydi.

**Frontend nima qiladi:** raqam/email almashtirish oynasiga "Joriy parol" maydonini qo'shish (faqat Google/Apple bilan kirgan, paroli yo'q akkauntda server uni talab qilmaydi). Profil tahririda telefon maydonini o'chirib, "Raqamni almashtirish" oqimiga yo'naltirish.

Batafsil: [Email va telefon](../api/auth/email-va-telefon.md), [Parol](../api/auth/parol.md).

## 5. Boshqa o'zgarishlar

- **Parol o'zgartirilganda** joriy qurilmadan boshqa hamma seanslar yopiladi (`session_revoked`). Seans yopilganda o'sha qurilmaning mobil push yozuvi ham o'chadi; ilova keyingi kirishda tokenni odatdagidek qayta yuboradi.
- **Kirish cheklovi:** bitta loginga 15 daqiqada 20 ta xato urinishdan keyin (IP dan qat'i nazar) `429`. [Kirish](../api/auth/kirish.md).
- **Ota-ona so'rovi:** o'quvchi rad etgan so'rovni 24 soat o'tmaguncha qayta yuborib bo'lmaydi: `429`, `retry_after`. [Ota-ona bog'lanishi](../api/auth/ota-ona-boglanishi.md).
- **Dars baholari:** `GET /lessons/<id>/ratings/` — o'quvchiga faqat o'z bahosi, ota-onaga farzandlariniki, o'qituvchiga hammasi. [Darsni baholash](../api/lessons/dars-baholash.md).
- **Darsni tahrirlash:** `PATCH /lessons/<id>/ {course}` faqat o'qituvchining o'z kursiga; boshqasiga `400`. Bekor qilingan darsni tugatish `400`.
- **Sertifikat:** faqat PDF, PNG, JPG, WEBP (10 MB gacha). [Sertifikatlar](../api/auth/sertifikatlar.md).
- **Noto'g'ri id parametri** (`?course=abc` va h.k.) endi `400 invalid` (avval `500`). [Xato formati](../umumiy/xato-formati.md).
- **Doska:** sahifa raqami 0..199, `width` son bo'lishi shart (aks holda `400`). [Doska sahifalari](../api/board/sahifalar.md).
- **Dars yozuvi:** jonli bo'lmagan darsga bo'lak `400`; umumiy hajm chegarasi; serverda joy qolmasa `507 insufficient_storage`. [Yozuv yuklash](../api/lessons/yozuv-yuklash.md).
- **Admin panel, `PUT /plans`:** yuborilmagan `limits` kalitlari o'zgarmaydi; `revenueMonthly` faqat amaldagi to'lovlar; statistikada faqat faol tasdiqlangan o'qituvchilar. [Tariflar](../api/admin-panel/tariflar.md).
- **Global qidiruv:** javob shakli o'zgarmadi, tezroq ishlaydi.

## Tegishli hujjatlar

- [O'qituvchi taklifi](../api/lessons/oqituvchi-taklifi.md)
- [Akkauntlarni bog'lash](../api/auth/akkaunt-boglash.md)
- [Email va telefon](../api/auth/email-va-telefon.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
