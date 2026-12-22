# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Loyiha

Yolup (kodda eski nomi "Fokus") — onlayn ta'lim platformasining **faqat backend'i**: Django 6.0 + DRF + SimpleJWT + Channels, LiveKit (jonli video). Frontend, mobil ilova va admin panel (`stats-yolup`) alohida loyihalarda; API va WebSocket shartnomasi ularga ta'sir qiladi.

Kod izohlari, docstring'lar, xato matnlari va commit xabarlari o'zbek tilida (lotin). Commit uslubi: `feat(homework): ...`, `fix(quizzes): ...`.

## Buyruqlar

```bash
python3.13 -m venv .venv && source .venv/bin/activate     # Windows: .venv/Scripts/activate
pip install -r requirements.txt -c constraints.txt
cp .env.example .env
docker compose up -d                                      # ixtiyoriy: Postgres, Redis, LiveKit

python manage.py migrate
python manage.py runserver                                # ASGI (daphne), WebSocket ham ishlaydi; /api/docs/
python manage.py seed_fake                                # demo: teacher / student / perents, parol: 1
```

Testlar (CI: `.github/workflows/backend.yml`, Python 3.13; `POSTGRES_DB=` bo'sh bo'lsa sqlite):

```bash
POSTGRES_DB= python manage.py test --parallel 4                       # hammasi
POSTGRES_DB= python manage.py test apps.homework                      # bitta modul
POSTGRES_DB= python manage.py test apps.chat.tests_channels.ChannelTests.test_create_from_a_course_adds_students_and_approved_parents
```

- `--parallel` da test xato bersa ko'pincha `TypeError: cannot pickle 'traceback' object` chiqib haqiqiy sabab yashirinadi; xatoni qidirganda `--parallel`siz yuriting.
- **CI faqat sqlite'da yuradi.** Postgresga xos xatolar (tranzaksiyasiz `select_for_update`, NUL belgisi, nullable JOIN qulflash, ulanishni yopish) sqlite'da ko'rinmaydi. `select_for_update`, xom SQL, yangi migratsiya yoki parallel so'rovga tegsangiz lokal Postgresda ham yuriting: `POSTGRES_DB=<baza> POSTGRES_USER=… POSTGRES_PASSWORD=… POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=<port> python manage.py test --noinput`. Postgresda faqat WebSocket consumer testlari (`notifications/tests_ws*`, `accounts/tests_otp_hardening` dagi WS testi) yiqiladi: consumer boshqa oqimda va test tranzaksiyasini ko'rmaydi, bu test muhiti cheklovi.

CI testlardan oldin shularni ham talab qiladi:

```bash
POSTGRES_DB= python manage.py makemigrations --check --dry-run        # model o'zgarsa migratsiya commit qilinadi
POSTGRES_DB= python manage.py check
python manage.py compilemessages                                      # gettext kerak
```

- Yozuvni birlashtirish/o'girish testlari tizimdagi haqiqiy `ffmpeg`, `ffprobe`, `mkvmerge` bilan ishlaydi.
- Linter/formatter sozlanmagan.
- Lokal `.venv` da `ModuleNotFoundError` (masalan `apps.accounts.tests_email_check` da `dns`) chiqsa, venv `requirements.txt` dan orqada qolgan: `pip install` ni qayta yuriting.
- `DJANGO_SETTINGS_MODULE=root.settings.stagetest` — `DEBUG=False` + manifest static bilan lokal diagnostika.
- `Makefile` target'lari (`make up/migrate/fake/shell/...`) lokal dev uchun emas: hammasi `docker-compose.prod.yml` stack'ida ishlaydi.

## Sozlamalar

`root/settings/__init__.py` `.env` ni yuklaydi va `DJANGO_ENV` bo'yicha `dev` (standart) yoki `prod` ni tanlaydi; umumiy qiymatlar `base.py` da. `prod.py` dev sirlari yoki Postgres'siz ishga tushishdan bosh tortadi.

Tashqi integratsiyalar (AI, SMS, email, push, Google/Apple, tashqi xizmatlar) env bo'sh bo'lsa **o'chiq** bo'ladi (endpoint 400/503 qaytaradi yoki jim o'tkazadi), platformaning qolgan qismi ishlayveradi. Yangi integratsiyada shu xulqni saqlang.

`'test' in sys.argv` bo'lsa umumiy throttle o'chadi va fon ishlari (`apps/core/background.py`) joyida bajariladi; `manage.py test` da parol hasher'i MD5. View'da `throttle_classes` aniq yozilgan bo'lsa (masalan `LoginView`) u testlarda ham ishlaydi va hisoblagich testdan testga o'tadi.

## Arxitektura

### Qatlamlar (`apps/<modul>/`)

- `views.py` yupqa: parse → service → serialize.
- `services.py` — barcha yozuvlar va biznes qarorlar; `@transaction.atomic`, muhim harakatda `apps.core.audit.record()`.
- `selectors.py` — "kim nimani ko'radi" querylari (`*_for(user)`). Ota-ona faqat `APPROVED` `ParentChildLink` dagi bolasini ko'radi; bu rozilik modelining kafolati.
- Ruxsatlar faqat `apps/core/permissions.py` dagi `ROLE_PERMISSIONS` registrida; view'da `RequirePerm('modul.amal')`. `is_approved=False` o'qituvchida hech qanday ruxsat yo'q, lekin ro'yxatdan o'tganda `is_approved` standart `True` (`accounts/services.py`: yangi o'qituvchi darhol ishlay oladi); bu qiymat faqat admin tasdig'ini bekor qilganda `False` bo'ladi.
- Modellar `TimeStampedUUIDModel` / `SoftDeleteModel` (`apps/core/models.py`) dan meros oladi: `objects` o'chirilganlarni ko'rsatmaydi, `all_objects` hammasini.
- Barcha API xatolari bitta konvertda: `{"success": false, "error": {code, message, details}}` (`apps/core/exceptions.py`).

Katta modullarda qo'shimcha mantiq alohida fayllarda (masalan `lessons/{schedule,payments,transcode,progress}.py`, `quizzes/ai_*.py`, `homework/{questions,ai_client}.py`).

### Muhim biznes qoidalari (kod o'qib bilib bo'lmaydigan)

- **Ota-ona ↔ farzand o'qituvchisi chati:** tasdiqlangan `ParentChildLink` + tasdiqlangan `Enrollment` bo'lsa `apps/chat/parent_rooms.py` 1:1 xonani darhol `ACTIVE` ochadi (signal: `apps/chat/signals.py`); mavjud bloklangan/spam/kutilayotgan xona o'zgarmaydi. Bog'lanish uzilsa xona qoladi, lekin `selectors.can_write` ota-ona uchun `children_teacher_ids` ni tekshirib yozishni yopadi.
- **Email almashtirish:** `User.email_ever_verified` (bir marta tasdiqlangan email bo'lgan, o'chirilmaydi) `True` bo'lsa `me/email/request/` joriy parol so'raydi; birinchi email parolsiz. `PATCH /auth/me/` orqali `email` o'zgarmaydi (faqat kod bilan). `MeSerializer.email_password_required` frontendga parol maydonini ko'rsatish-ko'rsatmaslikni aytadi. Shu qoidani yumshatmang: ochiq seansdan parol tiklash orqali akkaunt egallanadi.
- **A'zolik va davomat:** o'quvchi faqat guruhga QABUL QILINGANDAN keyingi (va chiqib turgan davridan tashqari) darslar bo'yicha hisoblanadi. `Enrollment.joined_at` (asl birinchi qo'shilgan payt; NULL bo'lsa `created_at`), `absent_from/absent_to` (oxirgi yo'qlik oralig'i). Chiqarilganda `Enrollment` o'chadi, lekin `archive_membership` izini `EnrollmentHistory` ga yozadi va qayta qo'shilganda `Enrollment.save()` asl sanani tiklaydi. Davomatning HAMMA hisobi (`lessons/selectors.joined_by`, `with_enrolled_at_lesson`, `attendance_summary.py`, `analytics/child.finished_lessons_for`, `analytics/selectors`) shu bitta qoidadan foydalanadi: yangi hisob yozsangiz ularni qayta ishlating. Ko'p-qiymatli bog'lanishda (`course__enrollments__...`) hamma shartni BITTA `filter()` ga yozing, aks holda boshqa o'quvchilarning yozuvlari ham mos keladi. Darsni baholash faqat darsga haqiqatan kirgan (`Attendance.joined_at`) o'quvchiga mumkin.
- **Bildirishnoma qoidasi:** har doim `kind` bering (bo'sh bo'lsa `muted_kinds` ishlamaydi). Yangi `kind` uchun `notifications/serializers.py` dagi `KIND_TITLES` va kerak bo'lsa `category_of` ga yozuv qo'shing, aks holda ro'yxat kartasida noto'g'ri sarlavha chiqadi. Ko'p qabul qiluvchiga `send_event` (o'chirib qo'ygan turni o'zi o'tkazib yuboradi). Ota-onaga xabar faqat tasdiqlangan `ParentChildLink` bo'yicha; bir ota-onaning ikki bolasi bitta guruhda bo'lsa BITTA xabar.
- **Dars vaqti va holati:** boshlangan, tugagan yoki bekor qilingan darsning vaqti ham, guruhi ham o'zgarmaydi (`lessons/services.check_lesson_move`); vaqt ko'chsa `lesson_rescheduled` eslatmalarni qayta yoqadi va guruhga bitta xabar beradi. Dars boshqa guruhga ko'chsa `detach_foreign_work` eski guruhning testi, vazifasi va materialini darsdan ajratadi. Jonli dars o'chirilmaydi, avval yakunlanadi.
- **Guruhdan chiqarish:** a'zolikni o'chiradigan har qanday yo'l `lessons/services.after_member_removed` ni chaqirsin: jonli dars, ovozli xona, doska va chat ulanishlari shu yerda yopiladi (ruxsat WebSocket'da faqat ulanish paytida tekshiriladi, LiveKit tokeni esa o'zi bekor bo'lmaydi).
- **Telefon va taklif kodi:** `UserSerializer` ularni `null` qaytaradi. Faqat haqli ko'ruvchi uchun (admin, tasdiqlangan ota-ona/farzand, guruh o'qituvchisi) `ContactUserSerializer` ishlating.
- **Imtihonga biriktirilgan test** imtihon tugaguncha o'quvchi va ota-onaga ko'rinmaydi. `opens_at` kelajakda bo'lgan test haqidagi xabarni `notify_opened_quizzes` ochilganda bir marta yuboradi (`Quiz.notified_at`).
- **Doska:** o'quvchi faqat ruxsat berilgan, hali guruhda, chetlatilmagan va dars tugamagan bo'lsa chizadi (`board/services.can_draw`); ruxsat yozuvining o'zi yetmaydi. PDF ni `fresh_pdf` orqali oling (doska o'zgargan bo'lsa qayta yasaydi).
- **Email bildirishnoma** faqat `email_verified` yoki `email_exempt` manzilga ketadi.

### Tranzaksiya va tuzoqlar

- `select_for_update()` ishlatadigan service `@transaction.atomic` ichida bo'lishi shart (dekorator bir marta noto'g'ri funksiyaga qo'yilgan edi: sqlite'da jim o'tadi, Postgresda `500`). Nullable `select_related` bilan birga `select_for_update(of=('self',))` kerak.
- Tekshiruv-keyin-yozuv (`can_submit`, holat tekshiruvi) parallel so'rovda poyga beradi: qatorni qulflang yoki `IntegrityError` ni savepoint ichida ushlang (`enroll`, `homework.submit`, `cancel_lesson` namuna).
- Funksiya ichida `_` ni o'zgaruvchi (`deleted, _ = ...`) qilmang: `gettext` soyalanib, xato yo'lida `UnboundLocalError` (500) chiqadi. `_details` / `_per_model` deng.
- `apps/core/background.py`: joyida (sinxron) bajarilganda chaqiruvchining DB ulanishi YOPILMAydi, faqat alohida oqim o'z ulanishini tozalaydi.
- JSON tanadagi NUL belgisi (`\u0000`) `NullCharMiddleware` da `400`; `/api/` dagi noma'lum yo'l va `500` JSON konvertda (`core/views.json_404/json_500`).
- So'rovdan kelgan matnga to'g'ridan-to'g'ri `.strip()`, vaqtga `parse_datetime` ishlatmang: `apps/core/text.py` dagi `clean_text` / `parse_moment` noto'g'ri turda 500 emas, shu maydon bo'yicha 400 beradi. JSON tana obyekt bo'lmasa `apps/core/parsers.py` 400 qaytaradi.
- Testda global `asyncio.run` ni patch qilmang (`async_to_sync` ham uni ishlatadi va test osilib qoladi): faqat modulning o'z nomini almashtiring (`live/tests_ban.py` namuna).
- `TWO_FACTOR_CHALLENGE_TTL` kod muddatidan (`otp.CODE_TTL`) mustaqil: kod muddatini o'zgartirsangiz boshqa muddatlar hisoblanib uzayib ketmasin.

### API yuzalari (`root/urls.py`)

- `/api/v1/...` — asosiy API (snake_case).
- `POST /api/v1/batch/` (panel uchun `/api/admin/v1/batch`) — 20 tagacha GET bitta so'rovda (`apps/core/batch.py`).
- `/api/v1/admin/...` — `accounts` va `chat` ning admin endpointlari.
- `/api/admin/v1/...` — `apps/adminpanel`, `stats-yolup` paneli uchun alohida kontrakt: javoblar **camelCase** (TypeScript tiplariga mos), URL'lar oxirida `/` yo'q, hammasi `user.manage` ruxsati bilan.

Auth: `apps/accounts/authentication.py::SessionJWTAuthentication` — JWT dagi `sid` bekor qilingan seans bo'lsa access token darhol rad etiladi.

### Real-time

`root/asgi.py`: chat, doska va bildirishnoma consumer'lari `JWTAuthMiddleware` ortida (`?token=<access>`; yopilish kodlari `4401` token yaroqsiz, `4403` a'zo emas). REST va WS bir xil service'ni chaqiradi; broadcast `realtime.py` modullari orqali `transaction.on_commit` dan keyin ketadi. `REDIS_URL` bo'lmasa channel layer va cache xotirada.

Bildirishnoma yuborish uchun `apps/notifications/services.py` dagi `send_notification` / `send_event` — WS, web push, FCM va email shu yerdan tarqaladi.

### Fon ishlari

Celery yo'q. Davriy ishlar — management command'lar, ularni bitta jarayon yurgizadi: `python manage.py run_scheduler` (ro'yxat `apps/core/management/commands/run_scheduler.py` dagi `JOBS`). Yangi davriy buyruqni shu ro'yxatga qo'shmasangiz, productionda hech qachon ishlamaydi. Fayl o'chiradigan vazifalar `OPTIONAL_JOBS` da turadi va faqat `--only` bilan aniq so'ralganda yuradi. Uzoq tashqi ishlar (AI test, uy vazifasi AI, imtihon Writing) `queued → ...` holatli yozuv sifatida saqlanadi va `sync_*` buyruqlari bilan bosqichma-bosqich yuritiladi.

### AI

- Uy vazifasini baholash **backend ichida emas**: `apps/homework/ai_client.py` tashqi AI-home-checker xizmatini chaqiradi (`deploy/ai-home-checker/`). Prompt va modellar bu repoga qo'shilmaydi. AI taklif qilgan bahoni o'qituvchi tasdiqlaydi (faqat test savolli vazifa o'zi tasdiqlanadi); baho faqat 5 ballik yoki bahosiz.
- AI test generatori va IELTS Writing backend ichida: `apps/quizzes/ai_exam.py`, `llm.py` (OpenAI-mos HTTP, SDK'siz). Sarf `AiUsage` jadvaliga yoziladi, o'qituvchiga oylik chegara bor (`ai_usage.py`).
- `standard` berilgan test yaratish alohida Test-creator xizmatiga boradi (`tc_client.py`, `deploy/test-creator/`).

### Dars yozuvlari

O'qituvchi brauzeri (WebM) yoki mobil ilovasi (MP4/M4A) video/audio'ni bo'lak-bo'lak yuklaydi. `apps/live/services.py` (`_normalize_webm`) WebM'ni qayta kodlashsiz birlashtiradi; telefon bo'laklari `ftyp` bo'yicha taniladi va kerak bo'lsa `_to_webm` orqali o'giriladi. Formatni bo'lak nomi yoki `Content-Type` bo'yicha taxmin qilmang.

`convert_recordings` (alohida `transcoder` xizmati) iOS uchun MP4 qiladi. Fayllar faqat auth/imzolangan stream orqali beriladi. Birlashtirishning biror qadami bajarilmasa yozuv baribir ochiladi, lekin sabab `merge_warning` ga yoziladi; yangi qadam qo'shsangiz xatoni shu ro'yxatga qo'shing, chunki `prune_recordings` shu maydonga qarab xom fayllarni saqlaydi (qo'shimcha ravishda o'chirishdan oldin nusxa davomiyligini asl fayllar bilan solishtiradi va qisqa nusxada sababni shu maydonga o'zi yozadi). Server tomonda LiveKit Egress ishlatilmaydi; koddagi `egress_id`, `EGRESS_OUTPUT_PREFIX` va `LessonRecording` dagi egress izohlari — eski qoldiq.

### Deploy topologiyasi

Ikki variant repoda bor: bitta server (`docker-compose.prod.yml`, `deploy/Caddyfile`) va ikki server (`deploy/app_server/`, `deploy/media_server/`). Ikkinchisida APP serverda `RECORDINGS_LOCAL=0`: yozuv fayllari faqat MEDIA serverda, shuning uchun fayl bilan ishlaydigan kod shu bayroqni hisobga olishi va scheduler vazifalari `--only` / `--skip` bilan bo'linishi kerak. Servis, env yoki scheduler vazifasi o'zgarsa, ikkala variantni tekshiring.

## Tarjima

Manba til — o'zbekcha: foydalanuvchiga ko'rinadigan matnlar `gettext_lazy as _` bilan o'raladi, tarjimalar `locale/{ru,en}/LC_MESSAGES/django.po` da (`Accept-Language` orqali tanlanadi). `.mo` fayllar gitda yo'q.

## Hujjatlar

`DOKUMENTATSIYA.md` (~400 KB) — barcha hujjatlar bitta faylda; to'liq o'qimang, mundarija yoki `grep` bilan kerakli bo'limni toping. PROJECT va ARCHITECTURE bo'limlari joriy holatni tasvirlaydi; sanali bo'limlar tarixiy, ziddiyat bo'lsa sanasi yangirog'i va kod to'g'ri.

### Frontend uchun hujjatlar: `api-docs` branchi

Frontend/mobil jamoa backend o'zgarishlarini `api-docs` branchidan oladi. **Har bir ishdan keyin** (API, WebSocket yoki mijoz ko'radigan xatti-harakat o'zgarsa) o'sha branchda sanali changelog yozuvi qo'shiladi va tegishli hujjat yangilanadi; formati branchning o'zida.

- Har bir funksiya alohida `.md` faylda (modul papkasi ichida); hammasini bitta faylga yig'ish mumkin emas. Yangi funksiya — yangi fayl.

- Bu orphan branch: unda faqat hujjatlar, kod yo'q. `main` ga merge qilinmaydi.
- Ishchi papkani almashtirmang: `git worktree add <vaqtinchalik papka> api-docs`, commit, keyin `git worktree remove`.
- Auditoriya tashqi: sirlar, server/deploy tafsilotlari va xavfsizlik kamchiliklari yozilmaydi.
- Push foydalanuvchi tasdig'i bilan qilinadi.
