# 2026-12-24: guruhni kod bo'yicha ko'rish, o'z so'rovlari, xona ichida tekshirish, "REC" belgisi

**Holat: deploy qilingan (2026-12-24).**

## 1. Guruhni qo'shilishdan oldin ko'rish

**Endpoint:** `GET /api/v1/courses/invite-preview/?code=ABC234` (yangi)

**Javob:** `{course_id, title, subject, teacher_name, requires_approval, my_status}`. Xatolar `courses/join/` bilan bir xil (`404`, `400`, `429`), faqat o'quvchi (`403`).

**Frontend nima qiladi:** kod kiritilgach avval shu javobni ko'rsatib tasdiqlating, keyin `join/` yuboring.

## 2. O'quvchining kutilayotgan so'rovlari

**Endpoint:** `GET /api/v1/courses/my-requests/` (yangi, sahifalangan)

**Frontend nima qiladi:** so'rov yuborilgan guruhda "so'rovingiz ko'rib chiqilmoqda" holatini ko'rsating. Hujjat: [guruhga qo'shilish](../api/lessons/guruhga-qoshilish.md).

## 3. Kirish huquqi xona ichida ham tekshiriladi

**Nima o'zgardi:** jonli dars va ovozli xonada kirish huquqi qolmagan foydalanuvchi uziladi.

**Frontend nima qiladi:** har kirishda yangi token oling; `PARTICIPANT_REMOVED` sababli uzilishda o'zi qayta ulanmasin.

## 4. Yozuv to'xtatilganda "REC" darhol o'chadi

**Endpoint:** `POST /api/v1/lessons/<id>/recording/video/finalize/`, `.../audio/finalize/`, `GET /api/v1/lessons/`

**Nima o'zgardi:** yuklangan har tur uchun `finalize` yuborilsa `recording_active` shu zahoti `false` (avval yana 5 daqiqa `true` turardi). Navbatda qolgan shu sessiya bo'lagi belgini qayta yoqmaydi, yangi `session` yoqadi.

**Frontend nima qiladi (mobil):** "To'xtatish" bosilganda darhol `finalize` yuboring (hozir faqat dars yakunida yuborilmoqda), navbat tugagach yana bir marta. Qayta yozishda yangi `session` oching.

## 5. Yetib kelmagan bo'laklar soni

**Endpoint:** `GET /api/v1/lessons/<id>/recording/`

**Yangi maydon:** `missing_chunks: {"video": n, "audio": n}`.

**Frontend nima qiladi:** `incomplete: true` bo'lsa o'qituvchiga yozuv to'liq emasligini ko'rsating.
