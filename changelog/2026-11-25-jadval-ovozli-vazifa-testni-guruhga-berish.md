# 2026-11-25: Jadval, ovozli vazifa, testni guruhga berish va boshqalar

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

- Yangi `GET /api/v1/schedule/?from=&to=`: darslar va guruhga berilgan testlar bitta jadvalda.
- Darslar ro'yxatining standart tartibi: yangisi birinchi. Materiallardagi guruhlar ham yangidan eskiga.
- O'qituvchining ovozli vazifasi: `voice, voice_duration_ms, remove_voice`, `GET homework/assignments/<id>/voice/`.
- Chatga yuborilgan fayllar Materiallarda ko'rinadi (`source: upload | chat`).
- `GET /api/v1/quizzes/` ga `?is_copy=` va `?status=` filtrlari; yangi `POST quizzes/<id>/assign/` (testni guruhga nusxalab berish).
- Doskada o'chirish sababi (`reason`) ixtiyoriy; bo'sh bo'lsa o'quvchiga xabar ketmaydi.
- Dars tugaganda o'qituvchiga `kind: "lesson.finished"` bildirishnomasi (faqat ilova ichida).
- Rol almashtirish telefonsiz, tasdiqlangan email bilan ham mumkin (`me.available_roles`, `me.role_switch_blocked`).
- Kirish tarixida (`auth/logins/?group=device`) yangi `last_seen_at` (oxirgi faollik); ro'yxat shu bo'yicha tartiblangan.

## Tegishli hujjatlar

- [Jadval](../api/lessons/jadval.md)
- [Vazifa fayli va ovozi](../api/homework/vazifa-fayllari.md)
- [Testni guruhga berish](../api/quizzes/guruhga-berish.md)
- [Kirish tarixi](../api/auth/kirish-tarixi.md)
- [Akkauntlar](../api/auth/akkaunt-boglash.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
