# 2026-12-18: davomat faqat qabuldan keyin, kod 5 daqiqa, so'rov va jonli hodisalar

**Holat: main** (PR #3 `main` ga qo'shilgan; productionga chiqqani alohida tasdiqlanmagan).

## 1. Davomat: guruhga keyin qo'shilgan o'quvchi "kelmadi" emas

**Endpointlar:** `GET /api/v1/courses/<id>/attendance/summary/`, `GET /api/v1/lessons/`, `GET /api/v1/courses/<id>/progress/` (davomat foizi).

**Nima o'zgardi:** o'quvchi faqat guruhga qabul qilingandan keyin o'tgan darslar bo'yicha hisoblanadi. Qabuldan oldingi darslar "kelmadi"ga yozilmaydi. Dars kartasidagi o'quvchilar soni ham dars paytidagi tarkib bo'yicha.

**So'rov/javob farqi:** maydon nomlari o'zgarmadi; `attendance_percent` va dars kartasidagi `students` qiymatlari boshqacha chiqadi. Yangi maydon yo'q.

**Frontend nima qiladi:** hech narsa. `lesson_count` guruhdagi barcha tugagan darslarni ko'rsatadi, o'quvchi `attended_count` esa o'ziga tegishli darslardan.

## 2. Tasdiqlash kodi 5 daqiqa, qayta tasdiqlash idempotent

**Endpointlar:** `POST /api/v1/auth/register/{phone,email}/request/`, `POST /api/v1/auth/register/{phone,email}/verify/`.

**Nima o'zgardi:** `expires_in` `120` o'rniga `300`. Tasdiqlangan kod 2 daqiqa ichida qayta yuborilsa o'sha token qaytadi (javob yo'qolgan holat). Noto'g'ri kod `400` bo'lib qoladi.

**Frontend nima qiladi:** taymerni `expires_in` dan oling (qattiq 120 yozmang). Tasdiqlash so'rovi tarmoq xatosi bilan tugasa o'sha kod bilan takrorlang.

## 3. Katalogdan yozilish so'rovi o'qituvchiga bildirishnoma beradi

**Endpointlar:** `POST /api/v1/courses/<id>/enroll/`, `GET /api/v1/courses/requests/`.

**Nima o'zgardi:** yangi `pending` so'rov yaratilganda guruh o'qituvchisiga `enrollment.requested` bildirishnomasi boradi (WS + push). So'rov `courses/requests/` ro'yxatida ko'rinadi.

**Frontend nima qiladi:** `enrollment.requested` kelganda "Qo'shilish so'rovlari" belgisini yangilang.

## 4. Jonli hodisalar

- **Yangi dars:** guruh o'quvchilariga `lesson.scheduled` (bitta so'rov uchun bitta xabar). [Hujjat](../api/lessons/yangi-dars-hodisasi.md).
- **Vazifa topshirildi:** AI tekshiruvi boshlanganda o'qituvchiga `homework_submitted`. [Hujjat](../api/homework/topshirish-hodisasi.md).

## 5. Boshqa maydonlar

- Uy vazifasi, o'qituvchi payload'i: `can_review` (bool), baholash tugmasini yoqish uchun ([baholash](../api/homework/baholash.md)).
- Chat xonasi: kurs guruhida `members_count` endi `null` emas (o'qituvchi + a'zolar); `online_count <= members_count`.
- `GET /api/v1/analytics/me/` bo'sh bo'lsa `reliability` va `avg_rating` `null` (0 yoki 100 emas). Mijoz `null` ni "—" deb ko'rsatsin.
- Tugagan (`finished`) dars `GET /api/v1/lessons/conflicts/` da vaqtni band qilmaydi; band deb ko'rsatilsa, mijoz o'zi tekshirayotgan bo'ladi.

## Tegishli hujjatlar

- [Davomat](../api/lessons/davomat.md)
- [Kodni qayta tasdiqlash](../api/auth/kodni-qayta-tasdiqlash.md)
- [Guruhga so'rov bildirishnomasi](../api/lessons/guruhga-sorov-bildirishnomasi.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
