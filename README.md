# Yolup backend: frontend va mobil jamoa uchun API hujjatlari

Bu `api-docs` branchida faqat hujjatlar turadi, kod yo'q. Backendda har bir ishdan keyin shu yerga yozuv qo'shiladi. Frontend, mobil ilova va admin panel jamoalari backenddagi o'zgarishlarni shu branchdan kuzatadi.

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

## Fayllar

| Fayl | Mazmuni |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | Sanali o'zgarishlar, yangisi tepada. **Birinchi shuni o'qing.** |
| [UMUMIY.md](UMUMIY.md) | Umumiy shartnoma: manzillar, autentifikatsiya, xatolar, sahifalash, cheklovlar, rollar |
| [WEBSOCKET.md](WEBSOCKET.md) | Chat, doska va bildirishnoma WebSocket'lari |
| [api/auth.md](api/auth.md) | Ro'yxatdan o'tish, kirish, profil, seanslar, ota-ona va farzand, akkauntlar |
| [api/lessons.md](api/lessons.md) | Guruhlar, darslar, jadval, yozuvlar, davomat, klublar |
| [api/live.md](api/live.md) | Jonli dars, ovozli xonalar, doska (REST) |
| [api/homework.md](api/homework.md) | Uy vazifasi va AI tekshiruv |
| [api/quizzes.md](api/quizzes.md) | Testlar, import, AI test yaratish, o'quvchi AI |
| [api/exams.md](api/exams.md) | Imtihonlar |
| [api/chat.md](api/chat.md) | Chat va kanallar (REST) |
| [api/notifications.md](api/notifications.md) | Bildirishnomalar va push |
| [api/boshqa.md](api/boshqa.md) | Tahlil, dashboard, monitoring, materiallar, qidiruv, support, yordam markazi |
| [api/admin-panel.md](api/admin-panel.md) | Admin panel API (`/api/admin/v1`, camelCase) |
| [CHANGELOG_QOIDA.md](CHANGELOG_QOIDA.md) | Hujjatni yangilash qoidasi va yozuv shabloni |

## Hujjat holati

Endpoint hujjatlari `main` branchining `76faa5b` commitiga (2026-12-04) mos. Undan keyingi o'zgarishlar CHANGELOG'da yoziladi, hali `main` ga tushmaganlari alohida belgilanadi.

Hujjat bilan server javobi farq qilsa, backend jamoasiga xabar bering.

## Belgilar

- `<API_DOMENI>`: server manzili. Uni backend jamoasidan oling.
- `<id>`, `<course_id>` va shunga o'xshashlar: yo'ldagi parametr (odatda UUID).
- `?` bilan tugagan maydon (`note?`): ixtiyoriy.
- "Kim" ustuni: `hammaga` (tokensiz), `kirgan` (istalgan tizimga kirgan foydalanuvchi) yoki ruxsat kaliti (`course.create` va h.k., [UMUMIY.md](UMUMIY.md) dagi jadval). Ruxsat kalitidan tashqari server obyektga tegishlilikni ham tekshiradi (masalan "shu guruh o'qituvchisi").
