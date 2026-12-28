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
- **CI faqat sqlite'da yuradi.** Postgresga xos xatolar (tranzaksiyasiz `select_for_update`, NUL belgisi, nullable JOIN qulflash, ulanishni yopish) sqlite'da ko'rinmaydi. `select_for_update`, xom SQL, yangi migratsiya yoki parallel so'rovga tegsangiz lokal Postgresda ham yuriting: `POSTGRES_DB=<baza> POSTGRES_USER=… POSTGRES_PASSWORD=… POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=<port> python manage.py test --noinput`. Bazaga tegadigan WebSocket testlari `TransactionTestCase` bo'lsin: `database_sync_to_async` `TestCase` tranzaksiyasida Postgres ulanishini yopib yuboradi (`the connection is closed`), sqlite'da bu ko'rinmaydi.

CI testlardan oldin shularni ham talab qiladi:

```bash
POSTGRES_DB= python manage.py makemigrations --check --dry-run        # model o'zgarsa migratsiya commit qilinadi
POSTGRES_DB= python manage.py check
python manage.py compilemessages                                      # gettext kerak
```

- CI'dagi `audit` (pip-audit) merge'ni to'xtatmaydi (`continue-on-error`): kutubxonada tuzatmasi chiqmagan zaiflik bo'lsa ham qizil bo'ladi. Merge uchun `test` o'tishi kerak; `audit` da esa yangi zaiflik chiqmaganini tekshiring.
- Yozuvni birlashtirish/o'girish testlari tizimdagi haqiqiy `ffmpeg`, `ffprobe`, `mkvmerge` bilan ishlaydi.
- Linter/formatter sozlanmagan.
- Lokal `.venv` da `ModuleNotFoundError` (masalan `apps.accounts.tests_email_check` da `dns`) chiqsa, venv `requirements.txt` dan orqada qolgan: `pip install` ni qayta yuriting.
- `DJANGO_SETTINGS_MODULE=root.settings.stagetest` — `DEBUG=False` + manifest static bilan lokal diagnostika.
- `Makefile` target'lari (`make up/migrate/fake/shell/...`) lokal dev uchun emas: ular production stack'larida (`docker-compose.prod.yml` yoki `deploy/app_server`) ishlaydi. `make reset-db` va `make wipe-data` server ma'lumotini qaytarib bo'lmaydigan qilib o'chiradi.
- `python scripts/smoke_test.py` — asosiy oqimning tez tekshiruvi (ro'yxatdan o'tish, bog'lanish, dars, davomat). Test bazasida emas, `.env` dagi bazada ishlaydi va `smoke_` bilan boshlanadigan foydalanuvchilarni o'chirib qayta yaratadi: faqat lokal bazada yuriting.

## Sozlamalar

`root/settings/__init__.py` `.env` ni yuklaydi va `DJANGO_ENV` bo'yicha `dev` (standart) yoki `prod` ni tanlaydi; umumiy qiymatlar `base.py` da. `prod.py` dev sirlari yoki Postgres'siz ishga tushishdan bosh tortadi.

Tashqi integratsiyalar (AI, SMS, email, push, Google/Apple, tashqi xizmatlar) env bo'sh bo'lsa **o'chiq** bo'ladi (endpoint 400/503 qaytaradi yoki jim o'tkazadi), platformaning qolgan qismi ishlayveradi. Yangi integratsiyada shu xulqni saqlang.

Xato kuzatuvi: Sentry (`apps/core/sentry.py`, `SENTRY_DSN` bo'sh bo'lsa o'chiq). `logger.error/exception` issue ochadi, `WARNING` Sentry Logs'ga boradi. So'rov tanasi, cookie, query, foydalanuvchi ma'lumoti va IP yuborilmaydi; yangi turdagi sir chiqsa `_PATTERNS` ga qo'shing.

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
- **A'zolik va davomat:** o'quvchi faqat guruhga QABUL QILINGANDAN keyingi (va chiqib turgan davridan tashqari) darslar bo'yicha hisoblanadi. `Enrollment.joined_at` (asl birinchi qo'shilgan payt; NULL bo'lsa `created_at`), `absent_from/absent_to` (oxirgi yo'qlik oralig'i). Chiqarilganda `Enrollment` o'chadi, lekin `archive_membership` izini `EnrollmentHistory` ga yozadi va qayta qo'shilganda `Enrollment.save()` asl sanani tiklaydi. Dars o'rtasida qabul qilingan o'quvchiga shu dars faqat u darsga KIRGAN bo'lsa sanaladi, kirmagan bo'lsa "kelmadi" emas (`lessons/selectors.counts_for`). Davomatning HAMMA hisobi (`lessons/selectors.counts_for`, `with_enrolled_at_lesson`, `with_attended_members`, `attendance_summary.py`, `analytics/child.finished_lessons_for`, `analytics/selectors`) shu bitta qoidadan foydalanadi: yangi hisob yozsangiz ularni qayta ishlating. Ko'p-qiymatli bog'lanishda (`course__enrollments__...`) hamma shartni BITTA `filter()` ga yozing, aks holda boshqa o'quvchilarning yozuvlari ham mos keladi. Darsni baholash faqat darsga haqiqatan kirgan (`Attendance.joined_at`) o'quvchiga mumkin.
- **Bildirishnoma qoidasi:** har doim `kind` bering (bo'sh bo'lsa `muted_kinds` ishlamaydi). Yangi `kind` uchun `notifications/serializers.py` dagi `KIND_TITLES` va kerak bo'lsa `category_of` ga yozuv qo'shing, aks holda ro'yxat kartasida noto'g'ri sarlavha chiqadi. Ko'p qabul qiluvchiga `send_event` (o'chirib qo'ygan turni o'zi o'tkazib yuboradi). Ota-onaga xabar faqat tasdiqlangan `ParentChildLink` bo'yicha; bir ota-onaning ikki bolasi bitta guruhda bo'lsa BITTA xabar.
- **Dars vaqti va holati:** boshlangan, tugagan yoki bekor qilingan darsning vaqti ham, guruhi ham o'zgarmaydi (`lessons/services.check_lesson_move`); vaqt ko'chsa `lesson_rescheduled` eslatmalarni qayta yoqadi va guruhga bitta xabar beradi. Dars boshqa guruhga ko'chsa `detach_foreign_work` eski guruhning testi, vazifasi va materialini darsdan ajratadi. Jonli dars o'chirilmaydi, avval yakunlanadi.
- **Jonli darsni uzaytirish:** `POST lessons/{id}/extend/` faqat `duration_min` ni oshiradi (jami `LESSON_MAX_DURATION_MIN`), o'qituvchining ustiga chiqib qolgan keyingi rejalashtirilgan darslarini shuncha suradi (zanjir bo'lib) va guruhga xabar beradi; `current_duration_min` takroriy bosishdan himoya. Tugash vaqti doim `starts_at + duration_min` (API'da `ends_at`). Tugashiga 10 daqiqa qolganda `send_lesson_ending_reminders` o'qituvchidan so'raydi (`ending_warned_at`, uzaytirilsa tozalanadi). Avtomatik yakunlashning mutlaq chegarasi birinchi boshlanishdan `duration_min + LESSON_AUTO_FINISH_CAP_MIN`.
- **Guruhdan chiqarish:** a'zolikni o'chiradigan har qanday yo'l `lessons/services.after_member_removed` ni chaqirsin: jonli dars, ovozli xona, doska va chat ulanishlari shu yerda yopiladi (ruxsat WebSocket'da faqat ulanish paytida tekshiriladi, LiveKit tokeni esa o'zi bekor bo'lmaydi).
- **Chatni yashirish ≠ guruhni o'chirish:** `DELETE chat/rooms/{id}/leave/` faqat ro'yxatdan yashiradi (guruh, materiallar joyida qoladi). Butunlay o'chirish: `courses/{id}/`, `clubs/{id}/`, `chat/channels/{id}/` ga `DELETE`; mijoz tugmani `capabilities.delete_room` bo'yicha ko'rsatadi. Guruh yoki klub o'chsa materiallari ham fayli bilan ketadi (`materials/services.delete_for_course`).
- **LiveKit tokeni bekor bo'lmaydi:** mijoz uni keshda saqlaydi (mobil ilova 90 daqiqa), shuning uchun chetlashtirilgan yoki guruhdan chiqarilgan odam serverga so'rov yubormay xonaga qaytishi mumkin. `apps/live/room_guard.py` (`enforce_room_access`, har 30 s) xonadagilarni bazaga solishtirib chiqaradi. Dars yoki ovozli xonaga kirish qoidasi o'zgarsa, shu faylni ham o'zgartiring.
- **Dars yozuvini boshlash/to'xtatish:** qurilmaga bog'liq emas: o'qituvchi tanlaydi (`Lesson.record_mode`, `apps/live/recording.py`, `PATCH lessons/{id}/recording-control/`), server (Egress) yozadi. `''` — eski mijoz so'ramagan (yozuv o'zi boshlanadi), `ask` — so'ralgan, javobgacha yozilmaydi. Yozuvni boshlaydigan har qanday yangi yo'l `egress.wanted` ni tekshirsin.
- **Telefon va taklif kodi:** `UserSerializer` ularni `null` qaytaradi. Faqat haqli ko'ruvchi uchun (admin, tasdiqlangan ota-ona/farzand, guruh o'qituvchisi) `ContactUserSerializer` ishlating.
- **Imtihonga biriktirilgan test** imtihon tugaguncha o'quvchi va ota-onaga ko'rinmaydi. `opens_at` kelajakda bo'lgan test haqidagi xabarni `notify_opened_quizzes` ochilganda bir marta yuboradi (`Quiz.notified_at`).
- **Imtihon vaqti sinxron:** bo'lim chegaralari saqlanmaydi, `starts_at` va bo'limlar davomiyligidan server soati bo'yicha hisoblanadi (`exams/services.timeline`; bo'limni oldin tugatgan o'quvchi uchun `student_timeline`). Kech kirgan o'quvchi faqat qolgan vaqtni oladi, qayta topshirish yo'q (`ExamAttempt` bitta).
- **Ovozli xona** (`apps/voice`): guruhda bir vaqtda faqat bitta faol xona bo'ladi (bazadagi cheklov `unique_active_voice_room_per_course`), oxirgi ishtirokchi chiqsa o'zi yopiladi. Xonani faqat o'qituvchi ochadi; taklif qilingan a'zo (`voice/services.invite`) so'rovsiz kiradi. `speak_mode=raise_hand` da o'quvchi tinglovchi bo'lib kiradi (`may_speak`), egasi qo'liga ruxsat bersa mikrofoni ochiladi; `room_guard` ruxsatsiz ochiq mikrofonni yopadi.
- **Kanalda izoh yo'q:** kanalga faqat o'qituvchi post yozadi, `thread_root_id` `400` qaytaradi. Eski izohlar bazada qoladi, lekin ko'rsatilmaydi. Bitta o'qituvchida bitta kanal; kanal Workspace materiallarida chiqmaydi (`materials/channels/` doim `[]`).
- **Chat push:** telefonga shu chatni ochib turmagan a'zoga boradi (ilova boshqa sahifada ochiq bo'lsa ham; `presence.viewing_ids`), brauzerga faqat oflayn a'zoga.
- **Til:** kirishda (`sessions.start_session`) so'rovning `Accept-Language` i `preferred_language` ga yoziladi: mijoz kirgach shu maydonga o'tadi.
- **Doskani ochish:** o'quvchi faqat jonli yoki tugagan dars doskasini ochadi (`board/services.not_open_reason`; REST `403`, WebSocket `4409`), o'qituvchi istalgan payt, ota-ona ochmaydi (`403`).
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

`root/asgi.py`: chat, doska va bildirishnoma consumer'lari `JWTAuthMiddleware` ortida (`?token=<access>`; yopilish kodlari `4401` token yaroqsiz, `4403` a'zo emas, `4409` dars boshlanmagan). REST va WS bir xil service'ni chaqiradi; broadcast `realtime.py` modullari orqali `transaction.on_commit` dan keyin ketadi. `REDIS_URL` bo'lmasa channel layer va cache xotirada.

Bildirishnoma yuborish uchun `apps/notifications/services.py` dagi `send_notification` / `send_event` — WS, web push, FCM va email shu yerdan tarqaladi.

### Fon ishlari

Celery yo'q. Davriy ishlar — management command'lar, ularni bitta jarayon yurgizadi: `python manage.py run_scheduler` (ro'yxat `apps/core/management/commands/run_scheduler.py` dagi `JOBS`). Yangi davriy buyruqni shu ro'yxatga qo'shmasangiz, productionda hech qachon ishlamaydi. Fayl o'chiradigan vazifalar `OPTIONAL_JOBS` da turadi va faqat `--only` bilan aniq so'ralganda yuradi. `record_resource_sample` ataylab scheduler'da emas: backend konteynerining o'z CPU/RAM holatini o'lchagani uchun shu konteyner ichida yuradi (compose fayllari). Uzoq tashqi ishlar (AI test, uy vazifasi AI, imtihon Writing) `queued → ...` holatli yozuv sifatida saqlanadi va `sync_*` buyruqlari bilan bosqichma-bosqich yuritiladi.

### AI

- Uy vazifasini baholash **backend ichida emas**: `apps/homework/ai_client.py` tashqi AI-home-checker xizmatini chaqiradi (`deploy/ai-home-checker/`). Prompt va modellar bu repoga qo'shilmaydi. AI taklif qilgan bahoni o'qituvchi tasdiqlaydi (faqat test savolli vazifa o'zi tasdiqlanadi); baho faqat 5 ballik yoki bahosiz.
- AI test generatori va IELTS Writing backend ichida: `apps/quizzes/ai_exam.py`, `llm.py` (OpenAI-mos HTTP, SDK'siz). Sarf `AiUsage` jadvaliga yoziladi, o'qituvchiga oylik chegara bor (`ai_usage.py`).
- `standard` berilgan test yaratish alohida Test-creator xizmatiga boradi (`tc_client.py`, `deploy/test-creator/`).

### Dars yozuvlari

O'qituvchi brauzeri (WebM) yoki mobil ilovasi (MP4/M4A) video/audio'ni bo'lak-bo'lak yuklaydi. `apps/live/services.py` (`_normalize_webm`) WebM'ni qayta kodlashsiz birlashtiradi; telefon bo'laklari `ftyp` bo'yicha taniladi va kerak bo'lsa `_to_webm` orqali o'giriladi. Formatni bo'lak nomi yoki `Content-Type` bo'yicha taxmin qilmang.

`convert_recordings` (alohida `transcoder` xizmati) iOS uchun MP4 qiladi. Fayllar faqat auth/imzolangan stream orqali beriladi. Birlashtirishning biror qadami bajarilmasa yozuv baribir ochiladi, lekin sabab `merge_warning` ga yoziladi; yangi qadam qo'shsangiz xatoni shu ro'yxatga qo'shing, chunki `prune_recordings` shu maydonga qarab xom fayllarni saqlaydi (qo'shimcha ravishda o'chirishdan oldin nusxa davomiyligini asl fayllar bilan solishtiradi va qisqa nusxada sababni shu maydonga o'zi yozadi). Server yozuvi (LiveKit Egress, `apps/live/egress.py`) `RECORDING_EGRESS=1` bo'lsa yoqiladi (standart o'chiq): jonli darsni server o'zi MP4 qilib yozadi (qurilmaga bog'liq emas), `sync_egress` (MEDIA `rec-cron`) uni boshlaydi va dars tugagach yakunlaydi. Egress kutilayotganda (`egress.waiting`) brauzer/ilova bo'laklari birlashtirilmaydi; Egress fayl bermasa ular zaxira bo'lib ishlatiladi. Yoqish uchun MEDIA'da `egress` compose profili va `livekit.egress.yaml` (Redis) kerak.

### Deploy topologiyasi

Ikki variant repoda bor: bitta server (`docker-compose.prod.yml`, `deploy/Caddyfile`) va ikki server (`deploy/app_server/`, `deploy/media_server/`). Ikkinchisida APP serverda `RECORDINGS_LOCAL=0`: yozuv fayllari faqat MEDIA serverda, shuning uchun fayl bilan ishlaydigan kod shu bayroqni hisobga olishi va scheduler vazifalari `--only` / `--skip` bilan bo'linishi kerak. Servis, env yoki scheduler vazifasi o'zgarsa, ikkala variantni tekshiring.

## Xatoga yo'l qo'ymaslik qoidalari

Quyidagilar bu loyihada qayta-qayta chiqqan xato turlari. Har o'zgarishda faqat o'zingiz yozgan joyni emas, shu naqsh takrorlangan boshqa joylarni ham qidiring (`grep`): bitta joyda topilgan xato odatda yana bir necha joyda bor.

**1. Ma'lumot jim yo'qolmasin.** Foydalanuvchi matnini `[:2000]` bilan qirqmang, `except: pass` bilan yutmang, saqlanmagan narsaga `200` qaytarmang. Uzun matn uchun `apps/core/limits.py` dagi `limited_text`, son uchun `clean_int`, sana uchun `check_ahead`, id ro'yxati uchun `clean_uuid_list`: hammasi shu maydon bo'yicha `400` beradi. Qirqish faqat server o'zi yasagan ko'rinish matnida (masalan push matni) mumkin. Fayl (xlsx, docx) yoki bazaga tashqi matn (AI javobi) yozishdan oldin `core/text.py` dagi `xml_safe` / `map_text` dan o'tkazing: boshqaruv belgisi va yarim emoji `500` beradi.

**2. So'rovdan kelgan hech narsaga ishonmang.** Har maydon noto'g'ri turda (son, ro'yxat, obyekt, `null`, `true`), bo'sh, juda katta yoki kalendar chetida (`0001-01-01`, `9999-12-31`) kelishi mumkin. Javob `4xx` bo'lsin, `500` hech qachon emas.
- `partial=True` ichki serializerlarga ham o'tadi va ularning majburiy maydon/standart qiymatlarini o'chiradi: ichki ro'yxat to'liq almashtirilsa `quizzes/serializers.py` dagi `StrictNested` dan foydalaning.
- Bazada yozuv bor, diskda fayl yo'q bo'lishi mumkin: faylni `apps/core/uploads.py` dagi `open_stored` bilan oching (`404`), `FileField` bo'shligini `.path` dan oldin tekshiring. Fayl nomi uchun `original_file_name`.
- Yangi endpointga noto'g'ri so'rovlar testi yozing (`apps/core/tests_odd_requests.py`, `tests_input_types.py` namuna).

**3. Bitta hisobning bitta manbasi bo'lsin.** Statistika, foiz, son yoki nomni yangi joyda qaytadan yozmang, borini chaqiring. Yangi hisobda javob bering: guruhdan chiqqanlar kiradimi, vazifa/test berilmagan o'quvchi kiradimi, tasdiqlanmagan AI bahosi kiradimi, maxraj nol bo'lsa nima bo'ladi. Ro'yxat kartasi va tafsilot sahifasi bir xil son ko'rsatishi shart. Test nomi faqat `quizzes/selectors.names_in_course` dan, avtomatik nom `free_name` dan olinadi.

**4. Vaqtni haqiqiy holatdan hisoblang.** Matnga sozlamadagi oraliqni ("15 daqiqadan keyin") emas, haqiqatan qolgan vaqtni yozing (`core/text.time_left`). Dars boshlanishi `Lesson.began_at` (so'rovda `selectors.began_at_expr`), `live_started_at` emas: u o'qituvchi har qayta kirganda yangilanadi. Tugagan ishning hisoblagichi (topshirilgan vazifa, yakunlangan dars) o'sishda davom etmasin.

**5. Bildirishnomada uch savol: kimga, qachon, necha marta.** Hodisadan ta'sirlanadigan hamma rolni (o'quvchi, ota-ona, o'qituvchi, admin) sanab chiqing. Qayta bosish, o'zgarmagan narsani qayta saqlash, qayta kirish yoki buyruqning qayta yurishi ikkinchi xabar yubormasin: holatni bazada belgilang va solishtirishni oxirgi yozuv bilan emas, butun tarix bilan qiling (`accounts/services._device_seen` namuna). Yuborish `transaction.on_commit` dan keyin.

**6. Ruxsat va holat hamma eshikda tekshirilsin.** Qoida REST, WebSocket, LiveKit tokeni, fayl manzili va batch'da bir xil bo'lsin: bittasida unutilsa, o'quvchi boshlanmagan darsga yoki yopiq faylga o'sha yo'ldan kiradi. Holatlarni (`scheduled`, `live`, `finished`, `cancelled`; qoralama, yopilgan) birma-bir ko'rib chiqing.

**7. Parallel so'rov va o'chirish.** O'qib-keyin-yozadigan joyda qatorni qulflang ("Tranzaksiya va tuzoqlar" bo'limi). O'chirishdan oldin nima yo'qolishini tekshiring: tarix, davomat va a'zolik izi saqlansin. Pul, tarif, ruxsat va o'chirish amallari `audit.record` ga yozilsin.

**8. Tugatishdan oldin.**
- Avval yiqiladigan test yozing va yiqilganini ko'ring, keyin tuzating.
- Har bir rol bilan tekshiring: o'quvchi, o'qituvchi, ota-ona, begona o'qituvchi, admin.
- To'liq to'plamni yuriting; tranzaksiya yoki so'rov o'zgarsa Postgresda ham.
- Yangi `_("...")` matnining ru/en tarjimasini qo'shing (`apps/core/tests_translations.py` tekshiradi). Tarjimadan oldin matn chiqadigan kodni o'qing: "o'chirish" ham mikrofonni, ham yozuvni o'chirish bo'lishi mumkin.
- Tekshirilmagan narsani "ishlaydi" demang: nima tekshirilgani va nima tekshirilmaganini alohida ayting.

## Tarjima

Atamalar: o'qituvchi = преподаватель / teacher, o'quvchi = учащийся / student, topshiriq (o'quvchi topshirgan ish) = работа / submission, vazifa = задание / homework yoki assignment. Manba til — o'zbekcha: foydalanuvchiga ko'rinadigan matnlar `gettext_lazy as _` bilan o'raladi, tarjimalar `locale/{ru,en}/LC_MESSAGES/django.po` da (`Accept-Language` orqali tanlanadi). `.mo` fayllar gitda yo'q.

## Ish tartibi

Ish `xazratbek` branchida qilinadi, `main` ga PR orqali qo'shiladi, keyin ikkala branch tenglashtiriladi.

## Hujjatlar

`DOKUMENTATSIYA.md` (~400 KB) — barcha hujjatlar bitta faylda; to'liq o'qimang, mundarija yoki `grep` bilan kerakli bo'limni toping. PROJECT va ARCHITECTURE bo'limlari joriy holatni tasvirlaydi; sanali bo'limlar tarixiy, ziddiyat bo'lsa sanasi yangirog'i va kod to'g'ri.

### Frontend uchun hujjatlar: `api-docs` branchi

Frontend/mobil jamoa backend o'zgarishlarini `api-docs` branchidan oladi. **Har bir ishdan keyin** (API, WebSocket yoki mijoz ko'radigan xatti-harakat o'zgarsa) o'sha branchda sanali changelog yozuvi qo'shiladi va tegishli hujjat yangilanadi; formati branchning o'zida.

- Har bir funksiya alohida `.md` faylda (modul papkasi ichida); hammasini bitta faylga yig'ish mumkin emas. Yangi funksiya — yangi fayl.

- Bu orphan branch: unda faqat hujjatlar, kod yo'q. `main` ga merge qilinmaydi.
- Ishchi papkani almashtirmang: `git worktree add <vaqtinchalik papka> api-docs`, commit, keyin `git worktree remove`.
- Auditoriya tashqi: sirlar, server/deploy tafsilotlari va xavfsizlik kamchiliklari yozilmaydi.
- Push foydalanuvchi tasdig'i bilan qilinadi.
