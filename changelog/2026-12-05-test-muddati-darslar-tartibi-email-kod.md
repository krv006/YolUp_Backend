# 2026-12-05: test muddati yopadi, darslar tartibi, email kodi xatning o'zida

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Muddati o'tgan testni yechib bo'lmaydi

**Endpointlar:** `GET /api/v1/quizzes/`, `GET /api/v1/quizzes/<id>/`, `POST /api/v1/quizzes/<id>/start/`, `POST /api/v1/quizzes/<id>/attempts/`

**Nima o'zgardi:** avval `due_at` faqat ko'rsatish uchun edi, test muddatdan keyin ham yechilardi. Endi `due_at` o'tgach test yopiladi. Muddatdan oldin boshlangan vaqtli urinish o'z taymeri tugaguncha yechiladi.

**So'rov/javob farqi:**

- yangi maydon `is_closed` (boolean): ro'yxatda va test sahifasida;
- `is_closed: true` bo'lsa test sahifasida `questions: []`, `groups: []`, ro'yxatda `session_ends_at: null`;
- `start` va `attempts` → `400`:

```json
{"success": false, "error": {"code": "quiz_closed", "message": "Test muddati tugagan: endi uni yechib bo'lmaydi.", "details": {"detail": "..."}}}
```

**Frontend nima qiladi:** "Muddati o'tgan" kartada `is_closed: true` bo'lsa "Yechish" va "Davom etish" tugmalarini yashiring yoki o'chirilgan holatda ko'rsating. Taymerni `session_ends_at` dan oling (yopiq testda `null`). `quiz_closed` xatosida test ro'yxatiga qaytaring. **Buzuvchi o'zgarish:** eski mijoz muddati o'tgan testni ochsa savollar bo'sh keladi va topshirish 400 qaytaradi.

## 2. Darslar ro'yxati: `ordering=relevance`

**Endpointlar:** `GET /api/v1/lessons/?ordering=relevance`

**Nima o'zgardi:** yangi tartib: avval jonli darslar, keyin bugungi va kelgusi rejalashtirilgan darslar (eng yaqini birinchi), oxirida o'tganlari (eng yangisi birinchi).

**So'rov/javob farqi:** javob maydonlari o'zgarmadi, faqat tartib.

**Frontend nima qiladi:** guruh chatidagi "Darslar" tabida hozir `ordering=starts_at` yuborilyapti, shuning uchun eng eski dars tepada, bugungisi pastda. Uni `ordering=relevance` ga almashtiring. Kalendar va jadvalda `ordering=starts_at` qolaversin. "Eng yangisi pastda" bo'lib qolgan boshqa dars ro'yxatlarida ham `relevance` yoki `-starts_at` ishlating.

## 3. Email tasdiqlash kodi: tashqi sahifa olib tashlandi

**Endpointlar:** `GET /api/copy-code/` **olib tashlandi**.

**Nima o'zgardi:** xatdagi "Kodni nusxalash" tugmasi alohida sahifaga olib ketardi. Endi kod xatning o'zida bitta blok: kompyuterda ikki marta bosilsa, telefonda bosib turilsa butun kod belgilanadi va nusxalanadi. Mavzu kod bilan boshlanadi, Gmail/iPhone o'zining "Kodni nusxalash" tugmasini chiqaradi.

**So'rov/javob farqi:** API so'rov va javoblari o'zgarmadi.

**Frontend nima qiladi:** hech narsa. Kod kiritish maydonida joylashtirish (paste) ishlashini tekshiring.

## Tegishli hujjatlar

- [Testni yechish](../api/quizzes/yechish.md)
- [Testlar](../api/quizzes/testlar.md)
- [Darslar](../api/lessons/darslar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
