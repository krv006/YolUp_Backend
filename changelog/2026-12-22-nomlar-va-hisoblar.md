# 2026-12-22: test nomlari ajraladi, statistika va bildirishnoma matnlari aniqlashtirildi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Test nomlari

**Endpointlar:** `GET /api/v1/analytics/me/`, o'qituvchi va farzand tahlili; mini-test, savol banki va AI test yaratish

**Nima o'zgardi:** bir xil nomli testlar tahlilda "Algebra (2)" ko'rinishida ajraladi, nomsiz testda mavzu chiqadi.

**So'rov/javob farqi:** `recent_attempts[]` ga `topic` va `attempt_number` qo'shildi; `quiz_title` bo'sh kelmaydi.

**Frontend nima qiladi:** "2-urinish" belgisini `attempt_number` dan oling, qatorni bosganda test tafsilotini `quiz_id` bo'yicha oching.

## 2. Ota-ona bilan chat

**Endpointlar:** `GET /api/v1/chat/rooms/`, `GET /api/v1/chat/rooms/<id>/`

**Nima o'zgardi:** o'qituvchi ota-ona kimning ota-onasi ekanini ko'radi.

**So'rov/javob farqi:** `other_user.children: [{id, name}]`, boshqa hollarda bo'sh ro'yxat.

**Frontend nima qiladi:** chat sarlavhasida farzandlar ismini ko'rsating.

## 3. Davomat

**Endpointlar:** davomat ko'rsatiladigan hamma joy

**Nima o'zgardi:** hisob dars birinchi marta boshlangan paytdan olinadi, o'qituvchi qayta kirsa o'zgarmaydi.

**So'rov/javob farqi:** maydonlar o'zgarmadi, qiymatlar aniqroq.

**Frontend nima qiladi:** o'zgarish shart emas.

## 4. Uy vazifasi sonlari

**Endpointlar:** `GET /api/v1/homework/assignments/`, `ai-stats/`

**Nima o'zgardi:** `pending_review_count` faqat vazifa berilgan o'quvchilarni, `avg_score` faqat tasdiqlangan baholarni, `checked` faqat AI tekshirganlarni sanaydi. Diqqat hisobi topshirish payti bilan tugaydi.

**So'rov/javob farqi:** maydonlar o'zgarmadi, qiymatlar kamayishi mumkin.

**Frontend nima qiladi:** sonlarni ilovada qayta hisoblamang.

## 5. Imtihon

**Endpointlar:** `GET /api/v1/exams/<id>/results/`, qo'lda baholash

**Nima o'zgardi:** guruh o'rtachasi faqat hozirgi guruh a'zolaridan hisoblanadi; bir vaqtda saqlangan ballar yo'qolmaydi.

**So'rov/javob farqi:** maydonlar o'zgarmadi.

**Frontend nima qiladi:** o'zgarish shart emas.

## 6. Eslatma va xavfsizlik xabarlari

**Endpointlar:** push, `GET /api/v1/notifications/`

**Nima o'zgardi:** eslatmada haqiqatan qolgan vaqt yoziladi. `security.new_device` faqat oldin ishlatilmagan qurilmada keladi. Parol tiklangandan keyin `must_change_password` `false` bo'ladi.

**So'rov/javob farqi:** maydonlar o'zgarmadi.

**Frontend nima qiladi:** matnni serverdan kelganicha ko'rsating.

## 7. Murojaat

**Endpointlar:** `POST /api/v1/support/tickets/<id>/reply/`

**Nima o'zgardi:** administrator o'zining murojaatiga yozsa, xabari savol bo'lib qoladi.

**So'rov/javob farqi:** shu holda `from_staff: false`.

**Frontend nima qiladi:** o'zgarish shart emas.

## 8. Testni tahrirlash

**Endpointlar:** `PATCH /api/v1/quizzes/<id>/`

**Nima o'zgardi:** `questions` yuborilsa, har bir savol yaratishdagi kabi to'liq tekshiriladi. `type`, `points` kelmasa standart qiymat qo'yiladi.

**So'rov/javob farqi:** to'liq bo'lmagan savol `400`, `details.questions` (ilgari umumiy server xatosi).

**Frontend nima qiladi:** savolni to'liq yuboring, faqat o'zgargan maydonini emas.

## 9. Topshiriq fayli va dars to'qnashuvi

**Endpointlar:** `GET /api/v1/homework/submissions/<id>/file/`, `GET /api/v1/lessons/conflicts/`

**Nima o'zgardi:** topshiriqda asosiy fayl bo'lmasa, `index` siz so'rov birinchi qo'shimcha faylni beradi. To'qnashuv so'rovida `start` hozirdan 2 yil oralig'ida bo'ladi.

**So'rov/javob farqi:** noto'g'ri `start` uchun `400`, `details.start`.

**Frontend nima qiladi:** o'zgarish shart emas.

## 10. Xabarlar tili

**Endpointlar:** hammasi

**Nima o'zgardi:** xato va bildirishnoma matnlarining hammasi rus va ingliz tiliga tarjima qilindi.

**So'rov/javob farqi:** `Accept-Language: ru` yoki `en` da `error.message` endi shu tilda keladi (ilgari ko'pi o'zbekcha edi).

**Frontend nima qiladi:** har so'rovda foydalanuvchi tilini `Accept-Language` da yuboring, matnga qarab mantiq qurmang.

## Tegishli hujjatlar

- [O'z statistikasi](../api/analytics/oz-statistikasi.md)
- [Testlar](../api/quizzes/testlar.md)
- [Chat xonalari](../api/chat/xonalar.md)
- [Vazifalar](../api/homework/vazifalar.md)
- [Davomat](../api/lessons/davomat.md)
- [Imtihon natijalari](../api/exams/natijalar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
