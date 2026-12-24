# 2026-12-04: 5 ballik baho, AI tekshiruv, qidiruvda `@`, "Umumiy" papka, email bandligi, admin panel qo'shimchalari

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## Uy vazifasi: faqat 5 ballik baho

- **Endpointlar:** `/api/v1/homework/assignments/` (yaratish, tahrirlash), `submissions/<id>/review/`, topshiriq javoblari.
- **Farq:** `grading` faqat `five` yoki `none`; eski `hundred` yuborilsa `five` bo'lib saqlanadi (`max_score: 5`). `review/` da `grade` 1-5; eski `overall_score` (0-100) 5 ballikka o'tkaziladi. O'qituvchi javobida yangi `ai_grade_value` (1-5). AI natijasi kelganda `grade_value` AI taklifi bilan to'ldiriladi (o'quvchiga tasdiqlanguncha ko'rinmaydi). Eski 100 ballik vazifalar va baholari 5 ballikka o'tkazildi.
- **Frontend:** 100 ballik tanlovni olib tashlang; bahoni `grade_value` dan ko'rsating, `overall_score` va `ai_overall_score` ni foydalanuvchiga chiqarmang.

## AI tekshiruv: qabul qilinadigan topshiriqlar

- **Farq:** bir nechta rasm yoki PDF birga tekshiriladi. Bir nechta Word yoki audio fayl AI'ga yuborilmaydi va o'qituvchiga qo'lda baholash uchun tushadi. O'qituvchining vazifa matnidagi rasmlar AI'ga berilmaydi (matni beriladi). Savolli vazifada ochiq savollarning AI ballari test ballari bilan birlashtiriladi.
- **Frontend:** AI natijasi bo'lmagan topshiriqni qo'lda baholash oqimiga yo'naltiring.

## Qidiruvda `@`

- **Endpointlar:** odam qidiruvi (global qidiruv, chat suhbatdoshi, a'zolar va mention, guruhga o'quvchi qo'shish, admin).
- **Farq:** so'rov boshidagi `@` e'tiborga olinmaydi.
- **Frontend:** `@` ni o'zingiz olib tashlashingiz shart emas.

## Materiallar: "Umumiy" papka faqat o'qituvchiga

- **Endpointlar:** `/api/v1/materials/`, `materials/courses/`, `materials/courses/<id>/lessons/`.
- **Farq:** darssiz fayllar va chatga yuborilgan fayllar o'quvchi va ota-onaga ko'rinmaydi va sanalmaydi. `general` obyektida yangi `available` (bool).
- **Frontend:** `general.available: false` bo'lsa "Umumiy" papkani yashiring.

## Email boshqa akkauntda bo'lsa

- **Endpointlar:** `auth/register/`, `auth/me/` (tahrirlash), email tasdiqlash va almashtirish.
- **Farq:** boshqa odamning akkauntidagi emailni ishlatib bo'lmaydi: `email` maydonida "Bu email boshqa akkauntda ishlatilgan." xatosi. Bir odamning bog'langan rol-akkauntlari bitta emailda qolaveradi. Email egasi uni kod bilan tasdiqlasa, boshqa akkauntlardagi tasdiqlanmagan shu manzil olib tashlanadi.
- **Frontend:** `email` maydoni xatosini forma ostida ko'rsating; `me.email` bo'sh bo'lib qolishi mumkinligini hisobga oling.

## Admin panel: mobil versiya uchun qo'shimchalar

- **Endpointlar (`/api/admin/v1/`):** yangi `POST teacher-applicants/<id>/reject`, `GET teachers/<id>/payments`, `GET system/recordings`.
- **Farq:** foydalanuvchi shakllarida `avatarUrl` (to'liq manzil); o'qituvchi statistikasida `attendanceRate, homeworkSubmitRate, testsCreated`; e'londa `title`; shikoyatda `number` va `chat`; tizim ma'lumotida `activeConnections, uptimePercent`; mijoz holatida `avgLatencyMs, videoResolution, micActive` (`packetLossPercent` `null`); murojaat javobiga multipart `attachments` (rasm, PDF, ovozli xabar).
- **Frontend (admin panel):** [admin panel hujjatlari](../api/admin-panel/README.md). Support ilovasida admin javobidagi audio biriktirmani ham ko'rsating.

## Tegishli hujjatlar

- [Baholash](../api/homework/baholash.md)
- [AI tekshiruv](../api/homework/ai-tekshiruv.md)
- [Qidiruv](../api/search/qidiruv.md)
- [Material papkalari](../api/materials/papkalar.md)
- [Profil](../api/auth/profil.md)
- [Admin panel](../api/admin-panel/README.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
