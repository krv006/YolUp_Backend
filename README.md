# Yolup backend: frontend va mobil jamoa uchun API hujjatlari

Bu `api-docs` branchida faqat hujjatlar turadi, kod yo'q. Backendda har bir ishdan keyin shu yerdagi hujjat yangilanadi. Frontend, mobil ilova va admin panel jamoalari backenddagi o'zgarishlarni shu branchdan kuzatadi.

Bu orphan (mustaqil tarixli) branch: u `main` ga merge qilinmaydi va `main` dan unga hech narsa merge qilinmaydi.

## Yangiliklarni olish

Quyidagi buyruqlar branch masofaviy repozitoriyga push qilingandan keyin ishlaydi.

Birinchi marta:

```bash
git fetch origin api-docs
git switch api-docs
```

Keyingi safarlar:

```bash
git switch api-docs
git pull
```

Joriy ishchi branchni almashtirmasdan o'qish:

```bash
git fetch origin api-docs
git show origin/api-docs:CHANGELOG.md
```

yoki alohida papkaga ochish:

```bash
git fetch origin api-docs
git worktree add ../yolup-api-docs api-docs
```

Oxirgi ko'rganingizdan beri nima o'zgarganini ko'rish (`<eski_commit>` o'rniga o'zingiz ko'rgan oxirgi commit):

```bash
git log --oneline <eski_commit>..origin/api-docs
git diff <eski_commit> origin/api-docs
```

## Tuzilma

Har bir funksiya alohida faylda. Har bir papkada `README.md` indeksi bor: qaysi fayl nimani qamraydi.

| Yo'l | Mazmuni |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | O'zgarishlar indeksi, yangisi tepada. **Birinchi shuni o'qing.** Yozuvlar `changelog/` papkasida |
| [umumiy/](umumiy/README.md) | Umumiy shartnoma: manzillar, autentifikatsiya, xatolar, sahifalash, cheklovlar, rollar |
| [websocket/](websocket/README.md) | WebSocket: ulanish, chat, doska, bildirishnomalar |
| [api/auth/](api/auth/README.md) | Ro'yxatdan o'tish, kirish, profil, seanslar, ota-ona va farzand, akkauntlar |
| [api/lessons/](api/lessons/README.md) | Guruhlar, darslar, jadval, yozuvlar, davomat, klublar |
| [api/live/](api/live/README.md) | Jonli dars |
| [api/voice-rooms/](api/voice-rooms/README.md) | Ovozli xonalar |
| [api/board/](api/board/README.md) | Doska (REST) |
| [api/homework/](api/homework/README.md) | Uy vazifasi va AI tekshiruv |
| [api/quizzes/](api/quizzes/README.md) | Testlar, import, AI test yaratish, o'quvchi AI |
| [api/exams/](api/exams/README.md) | Imtihonlar |
| [api/chat/](api/chat/README.md) | Chat va kanallar (REST) |
| [api/notifications/](api/notifications/README.md) | Bildirishnomalar va push |
| [api/analytics/](api/analytics/README.md) | Shaxsiy, farzand va platforma tahlili |
| [api/dashboard/](api/dashboard/README.md) | Bosh sahifa ma'lumotlari |
| [api/materials/](api/materials/README.md) | Materiallar |
| [api/search/](api/search/README.md) | Umumiy qidiruv |
| [api/support/](api/support/README.md) | Support murojaatlari |
| [api/help/](api/help/README.md) | Yordam markazi |
| [api/monitoring/](api/monitoring/README.md) | Monitoring |
| [api/tizim/](api/tizim/README.md) | Holat tekshiruvi va OpenAPI |
| [api/admin-panel/](api/admin-panel/README.md) | Admin panel API (`/api/admin/v1`, camelCase) |
| [CHANGELOG_QOIDA.md](CHANGELOG_QOIDA.md) | Hujjatni yangilash qoidasi va shablonlar |

## Hujjat yozish qoidasi (qisqacha)

- **Yangi funksiya** uchun `api/<modul>/` ichida **yangi alohida fayl** ochiladi va modul indeksiga qator qo'shiladi. Boshqa funksiya fayliga qo'shib yozilmaydi.
- **Mavjud funksiya** o'zgarsa, shu funksiyaning o'z fayli yangilanadi.
- Har bir o'zgarish uchun `changelog/` da **yangi fayl** va [CHANGELOG.md](CHANGELOG.md) indeksida **bitta qator** qo'shiladi.

To'liq qoida: [CHANGELOG_QOIDA.md](CHANGELOG_QOIDA.md).

## Hujjat holati

Endpoint hujjatlari `main` branchining `76faa5b` commitiga (2026-12-04) mos. Undan keyingi o'zgarishlar CHANGELOG'da yoziladi, hali `main` ga tushmaganlari alohida belgilanadi.

Hujjat bilan server javobi farq qilsa, backend jamoasiga xabar bering.

## Belgilar

- `<API_DOMENI>`: server manzili. Uni backend jamoasidan oling.
- `<id>`, `<course_id>` va shunga o'xshashlar: yo'ldagi parametr (odatda UUID).
- `?` bilan tugagan maydon (`note?`): ixtiyoriy.
- "Kim" ustuni: `hammaga` (tokensiz), `kirgan` (istalgan tizimga kirgan foydalanuvchi) yoki ruxsat kaliti (`course.create` va h.k., [rollar jadvali](umumiy/rollar-va-ruxsatlar.md)). Ruxsat kalitidan tashqari server obyektga tegishlilikni ham tekshiradi (masalan "shu guruh o'qituvchisi").
