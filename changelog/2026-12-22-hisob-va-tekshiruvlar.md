# 2026-12-22: hisob va tekshiruvlar

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Darsni ko'chirish va o'chirish

**Endpointlar:** `PATCH /api/v1/lessons/<id>/`, `DELETE /api/v1/lessons/<id>/`

**Nima o'zgardi:** vaqt va guruh faqat rejalashtirilgan darsda o'zgaradi, jonli dars o'chirilmaydi (`400`). Dars boshqa guruhga ko'chsa eski guruhning testi, vazifasi va materiallari darsdan ajraladi.

**Frontend nima qiladi:** `status` `scheduled` bo'lmasa vaqt va guruh maydonlarini yoping.

## 2. Davomat va natijalar

**Endpointlar:** `GET /api/v1/courses/<id>/attendance/summary/`, `GET /api/v1/courses/<id>/progress/`, `GET /api/v1/courses/<id>/students/<student_id>/progress/`

**So'rov/javob farqi:** xulosadagi har o'quvchi qatorida yangi `lesson_count`. `attendance.total` shu o'quvchiga tegishli darslar soni.

**Frontend nima qiladi:** o'quvchi yonidagi maxrajni uning o'z `lesson_count` idan oling.

## 3. Vazifalar

**Endpointlar:** `GET /api/v1/homework/assignments/`, `POST .../submit/`, `.../draft/`, `POST /api/v1/homework/submissions/<id>/request-resubmit/`

**Nima o'zgardi:** so'ralgan qayta topshirish muddat o'tgach ham qabul qilinadi. Sonlarga faqat hozirgi o'quvchilar kiradi, o'rtacha ball oxirgi topshiriqdan olinadi. Eski topshiriqni qaytarib bo'lmaydi, faqat oxirgisini (`400`).

**Frontend nima qiladi:** topshirish tugmasini faqat `can_submit` bo'yicha ko'rsating.

## 4. Testlar va imtihonlar

**Endpointlar:** `/api/v1/quizzes/...`

**Nima o'zgardi:**

- Imtihonga biriktirilgan test imtihon tugaguncha o'quvchi va ota-onaga `404`.
- `numeric` da chegaradagi javob to'g'ri; `o'`, `o‘`, `oʻ` bir xil; `ordering` da bir xil elementlar o'rin almashishi mumkin.
- `not-attempted/` faqat test berilganlardan; `stats/` o'quvchiga faqat javob bergan savollari; `share-results/` guruhsiz testda `400`.
- Excel importda javob ustuni `A, C` va variant matnini ham tushunadi, noma'lum matn `warnings` ga tushadi.

**Frontend nima qiladi:** imtihon savollarini faqat `/api/v1/exams/...` dan oling; import `warnings` ini o'qituvchiga ko'rsating.

## 5. Guruhga qo'shilish

**Endpointlar:** `POST /api/v1/courses/requests/respond/`, `POST /api/v1/courses/join/`

**Nima o'zgardi:** o'quvchi rad etgan taklifni o'qituvchi tasdiqlay olmaydi (`400`), lekin o'quvchi havola orqali o'zi qo'shila oladi.

**Frontend nima qiladi:** `400` matnini ko'rsating.

## 6. Noto'g'ri turdagi qiymatlar

**Endpointlar:** hammasi

**Nima o'zgardi:** noto'g'ri turdagi matn, mavjud bo'lmagan sana yoki obyekt bo'lmagan JSON tana `400` va maydon nomi bilan qaytadi.

**Frontend nima qiladi:** hech narsa.

## 7. Admin panel

**Endpointlar:** `PUT /api/admin/v1/plans`, `POST /api/admin/v1/demo-teachers`

**Nima o'zgardi:** tarif limiti 1-1000000 yoki `null`, `trialDays` 1-365, fan 100 va ism 150 belgigacha (`400`).

**Frontend nima qiladi:** formada shu chegaralarni qo'ying.

## Tegishli hujjatlar

- [Darslar](../api/lessons/darslar.md)
- [Davomat](../api/lessons/davomat.md)
- [Vazifalar](../api/homework/vazifalar.md)
- [Testni yechish](../api/quizzes/yechish.md)
- [Test natijalari](../api/quizzes/natijalar.md)
- [Xato formati](../umumiy/xato-formati.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
