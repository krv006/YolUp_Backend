# 2026-12-12: uy vazifasi — bir marta topshirish, AI izohini tahrirlash, o'qituvchiga shaxsiy yozish

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Vazifa bir marta topshiriladi

**Endpointlar:** `POST /api/v1/homework/assignments/<id>/submit/`, `GET /api/v1/homework/assignments/`,
`GET /api/v1/homework/assignments/<id>/`, topshiriq obyekti.

**Nima o'zgardi:** o'quvchi vazifani bir marta topshiradi va natijasini oladi. Yangi topshiriq faqat o'qituvchi qayta
topshirishni so'raganda (`request-resubmit/`) yoki oldingisi texnik xato (`error`) bilan tugaganda qabul qilinadi.
Avval istalgancha qayta topshirish mumkin edi.

**So'rov/javob farqi:**

- Topshirilgan vazifaga qayta `submit/` — `400`, `details.detail`: "Bu vazifani allaqachon topshirgansiz. Qayta topshirish
  faqat o'qituvchi so'raganda mumkin."
- O'quvchi uchun vazifada (ro'yxat va bitta vazifa) yangi `can_submit: bool`.
- Topshiriq obyektida yangi `can_resubmit: bool` — o'qituvchi qayta topshirishni so'ragan va bu eng so'nggi topshiriq.

**Frontend nima qiladi:** "Topshirish" tugmasini `can_submit` bo'yicha, "Qayta topshirish" tugmasini `can_resubmit`
bo'yicha ko'rsating (o'qituvchi javob bermaguncha yonmasin). **Buzuvchi o'zgarish:** tugmani shartsiz ko'rsatadigan eski
mijozda ikkinchi topshirish 400 qaytaradi.

## 2. O'qituvchi AI izohini tahrirlaydi

**Endpointlar:** yangi `PATCH /api/v1/homework/submissions/<id>/result/`.

**Nima o'zgardi:** o'qituvchi AI yozgan tahlil, to'g'ri javob, xatolar, maslahatlar va umumiy xulosani tuzata oladi.
Faqat yuborilgan maydonlar o'zgaradi; baho o'zgarmaydi. AI'ning asl natijasi `ai_result` da qoladi.

**So'rov/javob farqi:** `{feedback?, questions?: [{question_number, analysis?, expected_solution?, correct_answer?,
student_answer?, mistakes?, suggestions?}], summary?: {strengths?, weaknesses?, topics_to_review?, recommendations?}}`
-> `200`, topshiriq. Tahrirlangan natijada `result.edited_by_teacher: true`.

**Frontend nima qiladi:** o'qituvchining tekshirish sahifasida AI izohlarini tahrirlash imkonini qo'shing.

Batafsil: [AI izohini tahrirlash](../api/homework/ai-izohni-tahrirlash.md).

## 3. "O'qituvchiga yozish" shaxsiy chatga

**Endpointlar:** yangi `POST /api/v1/homework/submissions/<id>/ask-teacher/`.

**Nima o'zgardi:** o'quvchi topshiriq natijasi sahifasidan yozgan savol kurs guruhiga emas, o'qituvchining shaxsiy chatiga
tushadi. Xabarga vazifa avtomatik biriktiriladi: matn `«<vazifa>» uy vazifasi (baho: N) bo'yicha:` bilan boshlanadi va
xabarning `assignment` maydonida vazifa bor.

**So'rov/javob farqi:** `{text}` -> `201 {room_id, message}`.

**Frontend nima qiladi:** "O'qituvchiga yozish" tugmasi shu endpointga yuborsin (guruh chatiga emas); `room_id` bilan
shaxsiy chatga o'tish mumkin.

Batafsil: [O'qituvchiga yozish](../api/homework/oqituvchiga-yozish.md).
