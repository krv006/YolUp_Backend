# 2026-12-18: yopiq guruh, dars raqami, o'tkazib yuborilgan dars, mijoz uchun eslatmalar

**Holat: main** (PR #4 `main` ga qo'shilgan; productionga chiqqani alohida tasdiqlanmagan).

## 1. Yopiq guruh (`is_listed`)

**Endpointlar:** `POST/PATCH /api/v1/courses/`, `GET /api/v1/courses/catalog/`, `POST /api/v1/courses/<id>/enroll/`.

**Nima o'zgardi:** guruhda yangi `is_listed` (standart `true`). `false` guruh katalogda ko'rinmaydi, o'quvchi/ota-ona uni `enroll/` bilan so'ray olmaydi (`403`). Taklif havolasi va o'qituvchi taklifi ishlaydi. Batafsil: [yopiq guruh](../api/lessons/yopiq-guruh.md).

**Frontend nima qiladi:** sozlamalarga almashtirgich qo'shing; `403` xabarini ko'rsating.

## 2. Dars raqami va belgilar

**Endpointlar:** `GET /api/v1/lessons/`, `GET /api/v1/schedule/`, materiallar darslari.

**Nima o'zgardi:** dars payload'ida `number` (N-dars), `is_missed`, `blocks_slot`. Mavzusiz dars eslatmasi matni `Guruh · N-dars` bo'ladi. Batafsil: [dars raqami va belgilari](../api/lessons/dars-raqami-va-holat-belgilari.md).

**Frontend nima qiladi:** mavzusiz dars nomini `number` dan yasang; `is_missed` bo'lsa "O'tkazib yuborilgan"; band vaqtni `blocks_slot` bo'yicha hisoblang.

## 3. Mijoz tomonida bajariladigan ishlar (backend tayyor)

| Mavzu | Backend nima beradi | Mijoz nima qiladi |
|---|---|---|
| AI bahosini tasdiqlash | `can_review`, `ai_grade_value`, `POST /homework/submissions/<id>/review/` | `can_review == true` bo'lsa tugmani yoqing va `ai_grade_value` ni `grade_value` qilib yuboring |
| Bo'sh tahlil | `GET /analytics/me/`: ma'lumot yo'q bo'lsa `reliability`, `avg_rating` = `null` | `null` ni "—" deb chizing, 100% emas |
| Tugagan dars band emas | `blocks_slot`, `GET /lessons/conflicts/` | Band vaqtni o'zingiz hisoblasangiz `blocks_slot` ga qarang |
| Ota-ona bog'lanishini o'quvchi tasdiqlashi | bildirishnoma `link.request` (`link_type: link`, `link_id`), `GET /auth/links/`, `POST /auth/links/<id>/respond/ {action: approve\|decline}` | Bildirishnomani bosganda tasdiqlash ekranini oching |
| Ota-ona tablari pending bog'lanishda bo'sh | `GET /auth/links/` da `status: pending` | Tablar bo'sh bo'lsa "So'rov kutilmoqda" holatini `auth/links/` dan ko'rsating |
| "Qo'shilish" javobsiz | `POST /courses/<id>/enroll/` → `201` + `{status: "pending"}` | Javob kelganda "So'rov yuborildi" holatini ko'rsating; o'qituvchiga `enrollment.requested` boradi |
| Yangi dars/test jonli | `lesson.scheduled`, test e'lonida bildirishnoma | Hodisa kelganda ro'yxatni qayta so'rang |

## Tegishli hujjatlar

- [Yopiq guruh](../api/lessons/yopiq-guruh.md)
- [Dars raqami va belgilari](../api/lessons/dars-raqami-va-holat-belgilari.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
