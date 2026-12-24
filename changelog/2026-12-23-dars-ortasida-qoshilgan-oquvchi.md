# 2026-12-23: dars o'rtasida qo'shilgan o'quvchining davomati

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

**Endpointlar:**

- `GET /api/v1/courses/<id>/attendance/summary/`
- `GET /api/v1/lessons/`, `GET /api/v1/lessons/<id>/`
- `GET /api/v1/lessons/<id>/recording/`
- o'quvchi, ota-ona va o'qituvchi tahlilidagi davomat sonlari

**Nima o'zgardi:** dars ketayotganda guruhga qabul qilingan o'quvchi darsga **kirgan bo'lsa**, shu dars unga "keldi" bo'lib sanaladi. Kirmagan bo'lsa dars unga umuman sanalmaydi ("kelmadi" emas). Ilgari bu dars faqat o'qituvchi tahlilida ko'rinardi, o'quvchi va ota-onada esa yo'q edi.

**So'rov/javob farqi:** maydonlar o'zgarmadi, faqat qiymatlar:

- `attended_count`, `lesson_count`, `attendance_percent` va dars kartasidagi `students_count` shunday o'quvchini ham sanaydi.
- Dars kartasi va yozuv sahifasidagi `attendance_rate` faqat hozir guruhda bo'lgan o'quvchilardan hisoblanadi va 100 dan oshmaydi. `participants_count` avvalgidek darsga kirgan hamma o'quvchi soni, shuning uchun guruhdan chiqqanlar bo'lsa u `students_count` dan katta bo'lishi mumkin.

**Frontend nima qiladi:** hech narsa. Foizni `participants_count / students_count` dan o'zingiz hisoblamang, `attendance_rate` ni oling.
