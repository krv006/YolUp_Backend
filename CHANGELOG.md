# CHANGELOG: frontend va mobil jamoa uchun

Yangisi tepada. Yozuv formati: [CHANGELOG_QOIDA.md](CHANGELOG_QOIDA.md).

Holat belgilari: **hali main'da emas** (kod hali commit qilinmagan), **main** (`main` branchida; productionga chiqqani alohida tasdiqlanmagan), **deploy qilingan** (productionda).

---

## 2026-12-05: uy vazifasida AI ogohlantirishlari, dars yozuvi e'loni

**Holat: hali main branchga commit qilinmagan va deploy qilinmagan.**

### 1. Topshiriqning `error` maydonida ikki yangi tushuntirish matni

**Endpointlar:** `error` maydoni bo'lgan hamma topshiriq javoblari (`POST /api/v1/homework/assignments/<id>/submit/`, `GET /api/v1/homework/submissions/<id>/`, vazifa javobidagi `my_submission` va boshqalar).

**Nima o'zgardi:** o'qituvchi vazifaga biriktirgan fayl AI tomonidan o'qilmasa (rasm, skanerlangan PDF, `.doc` va shunga o'xshash), `error` da sabab keladi.

| Holat | `error` matni | Topshiriq holati |
|---|---|---|
| Vazifa sharti faqat shu faylda (tavsif, matn va ochiq savollar yo'q). AI'ga yuborilmaydi, qo'lda baholanadi | `Vazifa faylini AI o'qiy olmadi (rasm yoki skanerlangan fayl bo'lishi mumkin) — o'zingiz baholang.` | `status: pending_review`, o'qituvchida `ai_state: failed` |
| Shart boshqa joyda ham yozilgan. AI fayl hisobga olinmay baholaydi | `AI vazifa faylini o'qiy olmadi: baho faylsiz, faqat yozilgan shart bo'yicha qo'yilgan. Tekshirib tasdiqlang.` | `status: pending_review`, o'qituvchida `ai_state: ready` yoki `unscored`, **AI natijasi bor va `error` ham bo'sh emas** |

**Kimga keladi:** o'qituvchi va o'quvchiga; ota-ona javobida `error` bo'sh. O'qituvchi bahoni tasdiqlagandan keyin ham matn saqlanib qolishi mumkin; yangi muvaffaqiyatli AI tekshiruvida tozalanadi. Matnlar hozircha faqat o'zbekcha.

**Frontend nima qiladi:**

- `error` bo'sh bo'lmasa, AI natijasi mavjud bo'lsa ham uni **ogohlantirish** sifatida ko'rsating.
- `error` borligini "AI natijasi yo'q" deb talqin qilmang; natija bor-yo'qligini `ai_state` dan biling.
- Matnlar o'qituvchiga qaratilgan, shuning uchun ogohlantirishni o'qituvchi interfeysida ko'rsatish tavsiya etiladi.

### 2. AI qayta tekshiruvi: o'qib bo'lmaydigan vazifa fayli

**Endpoint:** `POST /api/v1/homework/submissions/<id>/recheck/`

**Nima o'zgardi:** vazifaning yagona mazmuni o'qib bo'lmaydigan fayl bo'lsa, `400` va aniq sabab qaytadi (avval umumiy "AI xizmati hozir javob bermayapti" xabari edi):

```json
{
  "success": false,
  "error": {
    "code": "invalid",
    "message": "Vazifa faylini AI o'qiy olmadi (rasm yoki skanerlangan fayl bo'lishi mumkin) — o'zingiz baholang.",
    "details": { "detail": "Vazifa faylini AI o'qiy olmadi (rasm yoki skanerlangan fayl bo'lishi mumkin) — o'zingiz baholang." }
  }
}
```

**Frontend nima qiladi:** `error.message` ni o'qituvchiga ko'rsating.

### 3. "Dars yozuvi tayyor" chat e'loni qayta uriniladi

**Nima o'zgardi:** yozuv tayyor bo'lganda chatga yuboriladigan e'lon muvaffaqiyatsiz bo'lsa, avtomatik qayta uriniladi (24 soatgacha). Shuning uchun e'lon bir necha daqiqa kechroq paydo bo'lishi mumkin.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** hech narsa.

---

## 2026-12-04

**Holat: main.**

### Uy vazifasi: faqat 5 ballik baho

- **Endpointlar:** `/api/v1/homework/assignments/` (yaratish, tahrirlash), `submissions/<id>/review/`, topshiriq javoblari.
- **Farq:** `grading` faqat `five` yoki `none`; eski `hundred` yuborilsa `five` bo'lib saqlanadi (`max_score: 5`). `review/` da `grade` 1-5; eski `overall_score` (0-100) 5 ballikka o'tkaziladi. O'qituvchi javobida yangi `ai_grade_value` (1-5). AI natijasi kelganda `grade_value` AI taklifi bilan to'ldiriladi (o'quvchiga tasdiqlanguncha ko'rinmaydi). Eski 100 ballik vazifalar va baholari 5 ballikka o'tkazildi.
- **Frontend:** 100 ballik tanlovni olib tashlang; bahoni `grade_value` dan ko'rsating, `overall_score` va `ai_overall_score` ni foydalanuvchiga chiqarmang.

### AI tekshiruv: qabul qilinadigan topshiriqlar

- **Farq:** bir nechta rasm yoki PDF birga tekshiriladi. Bir nechta Word yoki audio fayl AI'ga yuborilmaydi va o'qituvchiga qo'lda baholash uchun tushadi. O'qituvchining vazifa matnidagi rasmlar AI'ga berilmaydi (matni beriladi). Savolli vazifada ochiq savollarning AI ballari test ballari bilan birlashtiriladi.
- **Frontend:** AI natijasi bo'lmagan topshiriqni qo'lda baholash oqimiga yo'naltiring.

### Qidiruvda `@`

- **Endpointlar:** odam qidiruvi (global qidiruv, chat suhbatdoshi, a'zolar va mention, guruhga o'quvchi qo'shish, admin).
- **Farq:** so'rov boshidagi `@` e'tiborga olinmaydi.
- **Frontend:** `@` ni o'zingiz olib tashlashingiz shart emas.

### Materiallar: "Umumiy" papka faqat o'qituvchiga

- **Endpointlar:** `/api/v1/materials/`, `materials/courses/`, `materials/courses/<id>/lessons/`.
- **Farq:** darssiz fayllar va chatga yuborilgan fayllar o'quvchi va ota-onaga ko'rinmaydi va sanalmaydi. `general` obyektida yangi `available` (bool).
- **Frontend:** `general.available: false` bo'lsa "Umumiy" papkani yashiring.

### Email boshqa akkauntda bo'lsa

- **Endpointlar:** `auth/register/`, `auth/me/` (tahrirlash), email tasdiqlash va almashtirish.
- **Farq:** boshqa odamning akkauntidagi emailni ishlatib bo'lmaydi: `email` maydonida "Bu email boshqa akkauntda ishlatilgan." xatosi. Bir odamning bog'langan rol-akkauntlari bitta emailda qolaveradi. Email egasi uni kod bilan tasdiqlasa, boshqa akkauntlardagi tasdiqlanmagan shu manzil olib tashlanadi.
- **Frontend:** `email` maydoni xatosini forma ostida ko'rsating; `me.email` bo'sh bo'lib qolishi mumkinligini hisobga oling.

### Admin panel: mobil versiya uchun qo'shimchalar

- **Endpointlar (`/api/admin/v1/`):** yangi `POST teacher-applicants/<id>/reject`, `GET teachers/<id>/payments`, `GET system/recordings`.
- **Farq:** foydalanuvchi shakllarida `avatarUrl` (to'liq manzil); o'qituvchi statistikasida `attendanceRate, homeworkSubmitRate, testsCreated`; e'londa `title`; shikoyatda `number` va `chat`; tizim ma'lumotida `activeConnections, uptimePercent`; mijoz holatida `avgLatencyMs, videoResolution, micActive` (`packetLossPercent` `null`); murojaat javobiga multipart `attachments` (rasm, PDF, ovozli xabar).
- **Frontend (admin panel):** [api/admin-panel.md](api/admin-panel.md). Support ilovasida admin javobidagi audio biriktirmani ham ko'rsating.

---

## 2026-12-02

**Holat: main.**

### Yangi admin panel API: `/api/admin/v1/`

- Dashboard, tariflar va obunalar, bildirishnomalar, o'qituvchilar, tizim, murojaatlar, shikoyatlar, e'lonlar. camelCase, URL oxirida `/` yo'q. Shu jumladan `POST teachers/<id>/extend-subscription`.
- **Frontend (admin panel):** [api/admin-panel.md](api/admin-panel.md).

### Uy vazifasi

- Matnli javob (`comment`, qoralama) chegarasi 2000 dan **10000** belgiga ko'tarildi. Frontend maydon chegarasini yangilasin.
- Fayl va savolsiz vazifaga faqat izoh maydonida yozilgan javob ham AI tekshiruvga yuboriladi.
- `ai_summary` har doim matn (yoki `null`); to'liq tuzilma `ai_result.summary` da.

### Testlar

- `POST /api/v1/quizzes/` da `status: draft` bo'lsa savolsiz qoralama yaratish mumkin; e'lon qilishda kamida 1 ta savol kerak.

---

## 2026-12-01

**Holat: main.**

### Google Form'ni to'g'ri javoblar bilan import

- **Yangi endpointlar:** `quizzes/google-forms/status/`, `connect/`, `callback/`, `result/<nonce>/`.
- **Frontend:** `status.enabled: true` bo'lsa tugmani ko'rsating; oqim [api/quizzes.md](api/quizzes.md) da.

### AI uchun o'qituvchining oylik chegarasi

- O'qituvchining oylik AI chegarasi tugasa AI test yaratish ishi xato bilan tugaydi (xabar `error` da). Uy vazifasi tekshiruviga bu chegara 2026-12-04 dan qo'llanmaydi.
- **Frontend:** ish xatosi matnini ko'rsating.

---

## 2026-11-29

**Holat: main.**

### Yordam markazi

- **Yangi:** `GET help/config/` (tokensiz), `POST help/feedback/`, `POST support/tickets/<id>/rate/`, `GET support/attachments/<id>/`.
- **Farq:** murojaatda `number, category, device_info, queue_position, queue_minutes, unread, rating`; PNG, JPG, PDF biriktirish; `help/videos/?category=`.
- Materiallar: fayli yo'q (kutilayotgan yoki xato bilan tugagan) yozuv o'qituvchida video sifatida sanalmaydi.

---

## 2026-11-27

**Holat: main.**

- `GET /api/v1/homework/assignments/` `course` siz ham ishlaydi: hamma kurslar vazifalari bitta so'rovda.
- Materiallar: guruh va dars papkasidagi `file_count` video yozuv va doskani ham sanaydi; dars qatorida yangi `upload_count` (faqat yuklangan fayllar).
- Email bilan kirish: parol to'g'ri, lekin email tasdiqlanmagan bo'lsa buni bildiruvchi aniq xabar keladi. Frontend `error.message` ni ko'rsatsin.

---

## 2026-11-25

**Holat: main.**

- Yangi `GET /api/v1/schedule/?from=&to=`: darslar va guruhga berilgan testlar bitta jadvalda.
- Darslar ro'yxatining standart tartibi: yangisi birinchi. Materiallardagi guruhlar ham yangidan eskiga.
- O'qituvchining ovozli vazifasi: `voice, voice_duration_ms, remove_voice`, `GET homework/assignments/<id>/voice/`.
- Chatga yuborilgan fayllar Materiallarda ko'rinadi (`source: upload | chat`).
- `GET /api/v1/quizzes/` ga `?is_copy=` va `?status=` filtrlari; yangi `POST quizzes/<id>/assign/` (testni guruhga nusxalab berish).
- Doskada o'chirish sababi (`reason`) ixtiyoriy; bo'sh bo'lsa o'quvchiga xabar ketmaydi.
- Dars tugaganda o'qituvchiga `kind: "lesson.finished"` bildirishnomasi (faqat ilova ichida).
- Rol almashtirish telefonsiz, tasdiqlangan email bilan ham mumkin (`me.available_roles`, `me.role_switch_blocked`).
- Kirish tarixida (`auth/logins/?group=device`) yangi `last_seen_at` (oxirgi faollik); ro'yxat shu bo'yicha tartiblangan.
