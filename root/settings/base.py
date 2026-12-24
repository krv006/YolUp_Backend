"""Base settings — shared by every environment. Env-specific values live in dev.py/prod.py."""
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-dev-only-key-change-me')

# Vergul bilan: `ALLOWED_HOSTS=backend.yolup.uz,localhost`. Berilmasa '*' (dev). Prodda Caddy ham faqat o'z domenlarini
# o'tkazadi, bu ikkinchi himoya: soxta `Host` sarlavhasi `build_absolute_uri` havolalariga tushmasin.
ALLOWED_HOSTS = [h.strip() for h in os.getenv('ALLOWED_HOSTS', '').split(',') if h.strip()] or ['*']
if '*' not in ALLOWED_HOSTS:  # konteyner healthcheck'i va ichki so'rovlar (127.0.0.1:8000) doim o'tsin
    ALLOWED_HOSTS += [h for h in ('127.0.0.1', 'localhost') if h not in ALLOWED_HOSTS]

INSTALLED_APPS = [
    'daphne',  # runserver'ni ASGI (WebSocket) qiladi — staticfiles'dan OLDIN turishi shart
    'jazzmin',  # zamonaviy admin panel — django.contrib.admin'dan OLDIN
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # third party
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'drf_spectacular',
    'django_filters',
    'channels',
    # local apps
    'apps.core',
    'apps.accounts',
    'apps.lessons',
    'apps.live',
    'apps.voice',
    'apps.exams',
    'apps.chat',
    'apps.board',
    'apps.homework',
    'apps.notifications',
    'apps.quizzes',
    'apps.analytics',
    'apps.monitoring',
    'apps.materials',
    'apps.support',
    'apps.adminpanel',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'apps.core.middleware.RequestIDMiddleware',
    # har so'rov uchun bitta qator: logs/access.log (metod, yo'l, status, ms, foydalanuvchi, request id)
    'apps.core.access_log.AccessLogMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    # `Accept-Language` sarlavhasini o'qib, so'rov davomida faol tilni
    # (uz/ru/en) yoqadi — barcha `gettext_lazy`/`_()` bilan o'ralgan matnlar
    # shunga qarab tarjima qilinadi. Django hujjatidagi tavsiya joylashuv:
    # Session'dan keyin, Common'dan oldin.
    'django.middleware.locale.LocaleMiddleware',
    'apps.core.middleware.NullCharMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'root.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'root.wsgi.application'
ASGI_APPLICATION = 'root.asgi.application'

# Channel layer — chat WebSocket broadcast. Prod: Redis (REDIS_URL),
# dev/test: xotirada (bitta jarayon uchun yetarli).
if os.getenv('REDIS_URL'):
    CHANNEL_LAYERS = {
        'default': {
            'BACKEND': 'channels_redis.core.RedisChannelLayer',
            'CONFIG': {
                'hosts': [os.getenv('REDIS_URL')],
                # (2026-12-06) standart 100: typing/presence/doska hodisalari ko'p bo'lganda bitta ulanish navbati to'lib,
                # guruh xabarlari jimgina tushib qolardi
                'capacity': int(os.getenv('WS_CHANNEL_CAPACITY', '1500')),
                # standart 1 kun: undan uzoq ochiq turgan ulanish guruhdan "chiqib", hodisalarni olmay qolardi
                'group_expiry': int(os.getenv('WS_GROUP_EXPIRY', str(7 * 24 * 3600))),
            },
        }
    }
else:
    CHANNEL_LAYERS = {
        'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}
    }

AUTH_USER_MODEL = 'accounts.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

REST_FRAMEWORK = {
    'DEFAULT_PARSER_CLASSES': [
        'apps.core.parsers.JSONParser',
        'rest_framework.parsers.FormParser',
        'rest_framework.parsers.MultiPartParser',
    ],
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'apps.accounts.authentication.SessionJWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_PAGINATION_CLASS': 'apps.core.pagination.DefaultPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.ScopedRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        # Env bilan sozlanadi: maktab/o'quv markazi Wi-Fi'sidagi ko'p o'quvchi bitta IP'dan kirsa 'auth' chegarasini oshiring
        'anon': os.getenv('THROTTLE_ANON', '60/min'),
        'user': os.getenv('THROTTLE_USER', '240/min'),
        'auth': os.getenv('THROTTLE_AUTH', '30/min'),   # register / OTP / SMS / parol tiklash — bruteforce va SMS xarajati himoyasi (IP bo'yicha)
        # Faqat login (parol/2FA/ijtimoiy): maktab/markaz Wi-Fi'sida ko'p o'quvchi bitta IP'dan kiradi. Brute-force uchun alohida
        # (IP + login) chegarasi bor (accounts.views.LOGIN_FAIL_LIMIT).
        'login': os.getenv('THROTTLE_LOGIN', '300/min'),
        'client_health': os.getenv('THROTTLE_CLIENT_HEALTH', '12/min'),  # mijoz salomatlik hisoboti (darsda ~har 30 s)
        'lookup': os.getenv('THROTTLE_LOOKUP', '120/min'),  # yozish paytidagi tekshiruvlar (login bandligi)
        'solve': os.getenv('THROTTLE_SOLVE', '20/min'),  # formula yechuvchi (protsessor)
    },
    'EXCEPTION_HANDLER': 'apps.core.exceptions.custom_exception_handler',
}

# WebSocket orqali chat xabari DRF chegarasidan o'tmaydi: bitta foydalanuvchiga daqiqasiga shuncha xabar
CHAT_WS_MESSAGES_PER_MINUTE = int(os.getenv('CHAT_WS_MESSAGES_PER_MINUTE', '120'))

# Jonli darsni uzaytirish: o'qituvchi darsni ko'pi bilan shu umumiy davomiylikkacha cho'za oladi (daqiqa)
LESSON_MAX_DURATION_MIN = int(os.getenv('LESSON_MAX_DURATION_MIN', '240'))
# Avtomatik yakunlashning mutlaq chegarasi: birinchi boshlanishdan davomiylik + shuncha daqiqa (qayta kirish cho'zmaydi)
LESSON_AUTO_FINISH_CAP_MIN = int(os.getenv('LESSON_AUTO_FINISH_CAP_MIN', '60'))

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
}

# ─── Jazzmin — admin panel ko'rinishi (Fokus brendi) ───
JAZZMIN_SETTINGS = {
    'site_title': 'Fokus admin',
    'site_header': 'Fokus',
    'site_brand': '🎯 Fokus',
    'welcome_sign': 'Fokus — Boshqaruv paneli',
    'search_model': ['accounts.User', 'lessons.Course'],
    'topmenu_links': [
        {'name': 'API docs', 'url': '/api/docs/', 'new_window': True},
    ],
    'icons': {
        'accounts.User': 'fas fa-user',
        'accounts.ParentChildLink': 'fas fa-people-arrows',
        'accounts.Consent': 'fas fa-check-double',
        'lessons.Course': 'fas fa-book',
        'lessons.Lesson': 'fas fa-chalkboard-teacher',
        'lessons.Enrollment': 'fas fa-user-plus',
        'lessons.Attendance': 'fas fa-clipboard-check',
        'lessons.AttentionCheck': 'fas fa-eye',
        'lessons.FocusEvent': 'fas fa-door-open',
        'lessons.FocusAlert': 'fas fa-bell',
        'lessons.LessonRecording': 'fas fa-video',
        'chat.ChatRoom': 'fas fa-comments',
        'chat.Message': 'fas fa-comment',
        'chat.RoomRead': 'fas fa-check',
        'board.BoardSheet': 'fas fa-chalkboard',
        'board.BoardGrant': 'fas fa-hand-paper',
        'board.BoardErase': 'fas fa-eraser',
        'homework.Assignment': 'fas fa-tasks',
        'homework.Submission': 'fas fa-file-upload',
        'notifications.Notification': 'fas fa-bullhorn',
        'notifications.NotificationRecipient': 'fas fa-envelope-open-text',
        'core.AuditLog': 'fas fa-shield-alt',
    },
    'order_with_respect_to': [
        'accounts', 'lessons', 'homework', 'chat', 'board', 'notifications', 'core',
    ],
    'related_modal_active': True,
}
JAZZMIN_UI_TWEAKS = {
    'brand_colour': 'navbar-indigo',
    'accent': 'accent-indigo',
    'navbar': 'navbar-indigo navbar-dark',
    'sidebar': 'sidebar-dark-indigo',
    'theme': 'default',
    'dark_mode_theme': None,
}

# `/api/docs/` va `/api/schema/` hamma uchun ochiqmi (prod.py da sukut bo'yicha yopiq — apps/core/api_docs.py)
API_DOCS_PUBLIC = os.getenv('API_DOCS_PUBLIC', '1') == '1'

SPECTACULAR_SETTINGS = {
    'TITLE': 'Fokus EdTech API',
    'DESCRIPTION': "Onlayn ta'lim platformasi — jonli darslar, davomat, ota-ona paneli",
    'VERSION': '0.2.0',
    'SERVE_INCLUDE_SCHEMA': False,
    # Endpointlar modullar bo'yicha bo'limlarga ajratiladi (apps/core/api_docs.py: SECTIONS)
    'POSTPROCESSING_HOOKS': ['drf_spectacular.hooks.postprocess_schema_enums', 'apps.core.api_docs.assign_sections'],
    'SWAGGER_UI_SETTINGS': {
        'docExpansion': 'none',          # bo'limlar yopiq ochiladi — kerakligini bosib ochasiz
        'filter': True,                  # yuqorida bo'lim bo'yicha qidiruv maydoni
        'persistAuthorization': True,    # "Authorize" dagi token sahifa yangilanganda saqlanadi
        'displayRequestDuration': True,
    },
}

# Redis cache (throttling, sessions-ready). REDIS_URL yo'q bo'lsa dev.py locmem beradi.
if os.getenv('REDIS_URL'):
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': os.getenv('REDIS_URL'),
        }
    }

CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    # frontend (Vercel):
    "https://edu-front-silk.vercel.app",
    # admin panel (stats-yolup) frontendi:
    "https://stats-yolup-frontend.vercel.app",
    # prod API domeni:
    "https://edu.thesofmebel.uz",
]
# .env dagi `CORS_ALLOWED_ORIGINS` (vergul bilan) shu ro'yxat USTIGA qo'shiladi — yangi frontend domeni uchun kod o'zgarmasin.
# Oxiridagi `/` olib tashlanadi (`https://x.uz/` -> `https://x.uz`): aks holda django-cors-headers uni xato deb hisoblaydi.
CORS_ALLOWED_ORIGINS += [
    origin for origin in dict.fromkeys(o.strip().rstrip('/') for o in os.getenv('CORS_ALLOWED_ORIGINS', '').split(','))
    if origin and origin not in CORS_ALLOWED_ORIGINS
]

# Vercel preview buildlari (har deployda yangi subdomen) ham ishlasin — faqat shu loyiha (`edu-front...`), har qanday
# `*.vercel.app` emas (begona ilova bilan CORS ochilmasin)
CORS_ALLOWED_ORIGIN_REGEXES = [r"^https://edu-front[\w-]*\.vercel\.app$"]

CORS_ALLOW_CREDENTIALS = True

# Frontend har so'rovga X-Request-ID qo'shadi; ruxsat etilmasa brauzer to'g'ridan-to'g'ri (proxy'siz) so'rovlarni
# preflight bosqichida to'xtatadi (katta fayl yuklash shu domenga to'g'ridan-to'g'ri ketadi).
from corsheaders.defaults import default_headers  # noqa: E402

# x-client-page: frontend sahifa nomi (access log); sentry-trace, baggage: web Sentry tracing qo'shsa preflight yiqilmasin
CORS_ALLOW_HEADERS = (*default_headers, 'x-request-id', 'x-client-page', 'sentry-trace', 'baggage')
CORS_EXPOSE_HEADERS = ['x-request-id']

CSRF_TRUSTED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "https://edu-front-silk.vercel.app",
    "https://edu.thesofmebel.uz",
]

# LiveKit (self-hosted)
LIVEKIT_API_KEY = os.getenv('LIVEKIT_API_KEY', 'devkey')
LIVEKIT_API_SECRET = os.getenv('LIVEKIT_API_SECRET', 'devsecret_change_me_32chars_min!')
LIVEKIT_URL = os.getenv('LIVEKIT_URL', 'ws://localhost:7880')
# Server-server API (egress/moderation) — prod'da docker ichki manzili
LIVEKIT_API_URL = os.getenv('LIVEKIT_API_URL', '')

# Dars video yozuvlari (LiveKit Egress fayllari) — auth endpoint orqali beriladi
RECORDINGS_DIR = Path(os.getenv('RECORDINGS_DIR', BASE_DIR / 'recordings'))
RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
# Yozuv fayllari shu serverda turadimi? Ikki serverli joylashtirishda sayt (APP) serverida `0` — fayllar MEDIA serverda,
# birlashtirish va tiklashni o'sha yerdagi jarayonlar bajaradi. Bitta serverda (standart) `1`.
RECORDINGS_LOCAL = os.getenv('RECORDINGS_LOCAL', '1') != '0'
# Bu server nomi (monitoringda ajratish uchun): 'core' (sayt/baza) yoki 'media' (video/yozuv). Bo'sh = bitta server.
# Ota-ona -> o'quvchi bog'lanish so'rovi (PENDING) shuncha kundan keyin avtomatik yopiladi
LINK_REQUEST_TTL_DAYS = int(os.getenv('LINK_REQUEST_TTL_DAYS', '7'))
SERVER_ROLE = os.getenv('SERVER_ROLE', '')
# Egress konteyneri fayl yozadigan yo'l (uning FS'ida) — compose'da /out; `RECORDINGS_DIR` bilan bir papka
EGRESS_OUTPUT_PREFIX = os.getenv('EGRESS_OUTPUT_PREFIX', '/out')
# Darsni server o'zi yozadi (LiveKit Egress, apps/live/egress.py): har qanday qurilmadan o'tkazilgan dars yoziladi.
# Standart o'chiq — yoqishdan oldin MEDIA serverda `egress` xizmati va LiveKit'ga Redis kerak (deploy/media_server).
RECORDING_EGRESS = os.getenv('RECORDING_EGRESS', '0') == '1'
EGRESS_LAYOUT = os.getenv('EGRESS_LAYOUT', 'speaker')  # speaker: ekran ulashilsa — u katta, bo'lmasa gapirayotgan odam
EGRESS_WIDTH = int(os.getenv('EGRESS_WIDTH', '1280'))
EGRESS_HEIGHT = int(os.getenv('EGRESS_HEIGHT', '720'))
EGRESS_FRAMERATE = int(os.getenv('EGRESS_FRAMERATE', '15'))   # dars (doska/ekran) uchun yetarli, CPU va disk 2 baravar kam
EGRESS_VIDEO_BITRATE = int(os.getenv('EGRESS_VIDEO_BITRATE', '1500'))  # kbps: ~0,7 GB/soat
EGRESS_AUDIO_BITRATE = int(os.getenv('EGRESS_AUDIO_BITRATE', '96'))

# Fokus nazorati: 1- va 2-marta oynadan chiqishda o'quvchining o'ziga ogohlantirish,
# shu chegaradan keyin ota-onaga signal (EPAM imtihon nazorati uslubi — EduTech.docx)
FOCUS_PARENT_ALERT_THRESHOLD = int(os.getenv('FOCUS_PARENT_ALERT_THRESHOLD', '3'))

# Tashqi AI-home-checker xizmati (uy vazifasini AI bilan tekshirish). Sozlanmasa
# (HOMEWORK_AI_URL bo'sh) uy vazifasi to'g'ridan-to'g'ri o'qituvchiga tushadi.
HOMEWORK_AI_URL = os.getenv('HOMEWORK_AI_URL', '')              # masalan http://checker-api:8000
HOMEWORK_AI_ORG_KEY = os.getenv('HOMEWORK_AI_ORG_KEY', '')      # xizmatdagi tashkilot kaliti (hwck_...)
HOMEWORK_AI_INTERNAL_KEY = os.getenv('HOMEWORK_AI_INTERNAL_KEY', '')
HOMEWORK_AI_TIMEOUT = 30                                          # soniya (bitta HTTP so'rov)
HOMEWORK_AI_GIVE_UP_MINUTES = 15                                  # shundan keyin qo'lda baholashga o'tadi

# Tashqi Test-creator xizmati (RJalol/Test-creator): o'qituvchi materialidan AI bilan test yaratadi.
# Alohida Docker xizmati (`deploy/test-creator/`), tashqariga ochilmaydi. TEST_CREATOR_URL bo'sh bo'lsa
# "AI bilan test yaratish" o'chiq (endpoint 400 qaytaradi), platformaning qolgan qismiga ta'sir qilmaydi.
TEST_CREATOR_URL = os.getenv('TEST_CREATOR_URL', '')                      # masalan http://tc-api:8000/api/v1
TEST_CREATOR_EMAIL = os.getenv('TEST_CREATOR_EMAIL', '')                  # xizmat hisobi (platforma nomidan kiradi)
TEST_CREATOR_PASSWORD = os.getenv('TEST_CREATOR_PASSWORD', '')
TEST_CREATOR_ORG_NAME = os.getenv('TEST_CREATOR_ORG_NAME', 'Edu Platform')
TEST_CREATOR_TIMEOUT = 30                                                  # soniya (oddiy HTTP so'rov)
TEST_CREATOR_GENERATE_TIMEOUT = 600                                        # soniya (savollarni yaratish — uzoq)
TEST_CREATOR_GIVE_UP_MINUTES = 45                                          # shundan keyin ish "xato" bo'ladi

# Imtihon qoidalari bo'yicha AI test generatori (apps/quizzes/ai_exam.py): OpenAI-mos Chat Completions API.
# OPENAI_API_KEY bo'sh bo'lsa generator o'chiq (endpoint 400 qaytaradi), qolgan platforma ishlayveradi.
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')

# SMS (parolni tiklash, 2FA). Bo'sh = provayder ulanmagan (503). `console` — faqat log. Eskiz.uz: ESKIZ_EMAIL/ESKIZ_PASSWORD.
SMS_BACKEND = os.getenv('SMS_BACKEND', '')
ESKIZ_EMAIL = os.getenv('ESKIZ_EMAIL', '')
ESKIZ_PASSWORD = os.getenv('ESKIZ_PASSWORD', '')
ESKIZ_FROM = os.getenv('ESKIZ_FROM', '4546')
# SMS pumping'dan himoya: ruxsat etilgan davlat kodlari (vergul bilan; bo'sh — hammasi) va platforma bo'yicha kunlik chegara (0 — cheksiz)
SMS_ALLOWED_PREFIXES = os.getenv('SMS_ALLOWED_PREFIXES', '998')
SMS_DAILY_BUDGET = int(os.getenv('SMS_DAILY_BUDGET', '3000'))
SMS_CODE_TEMPLATE = os.getenv('SMS_CODE_TEMPLATE', 'YolUp tasdiqlash kodi: {code}. Hech kimga bermang.')

# Email (tasdiqlash kodi, bildirishnoma xatlari). EMAIL_HOST bo'sh = ulanmagan: tasdiqlash 503 beradi, xatnoma jim o'tkazib yuboriladi.
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', '1') == '1'
EMAIL_USE_SSL = os.getenv('EMAIL_USE_SSL', '0') == '1'
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'YolUp <no-reply@yolup.uz>')
# Ochiq ro'yxatdan o'tishda tasdiqlangan email (`email_token`) majburiy. Standart O'CHIQ: avval SMTP ulanadi va frontend email
# qadamini qo'shadi, keyin serverda REGISTER_REQUIRES_EMAIL=1 qilinadi.
REGISTER_REQUIRES_EMAIL = os.getenv('REGISTER_REQUIRES_EMAIL', '0') == '1'
# Mavjud (emailsiz/tasdiqlanmagan) foydalanuvchilar uchun muhlat (YYYY-MM-DD): `/auth/me/` da `email_setup_deadline` bo'lib chiqadi;
# shu sanadan keyin frontend email qo'shishni majburiy qiladi. Bo'sh = muhlat belgilanmagan.
EMAIL_SETUP_DEADLINE = os.getenv('EMAIL_SETUP_DEADLINE', '')
if EMAIL_HOST:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'

# Push va xatnomalar alohida oqimda yuboriladi (so'rovni sekinlashtirmaslik uchun); testlarda — joyida.
import sys as _sys  # noqa: E402

BACKGROUND_ASYNC = os.getenv('BACKGROUND_ASYNC', '1') == '1' and 'test' not in _sys.argv
# Kod yuborishdan oldin email domeni DNS orqali tekshiriladi (apps/core/email_check.py); testlar tarmoqqa chiqmaydi
EMAIL_DNS_CHECK = os.getenv('EMAIL_DNS_CHECK', '1') == '1' and 'test' not in _sys.argv

# Seanslarda shahar: MaxMind GeoLite2-City (.mmdb) fayli yo'li. Bo'sh = shahar aniqlanmaydi (`null`).
GEOIP_CITY_DB = os.getenv('GEOIP_CITY_DB', '')

# Guruhga taklif havolasi: https://<domen>/j/<kod>
INVITE_BASE_URL = os.getenv('INVITE_BASE_URL', 'https://yolup.uz')
# Email xatlari: logo rasmi (bo'sh — logo o'rniga "Y" belgisi)
EMAIL_LOGO_URL = os.getenv('EMAIL_LOGO_URL', '')
# Backend'ning ochiq manzili (email'dagi "Nusxalash" tugmasi /api/copy-code/ ga olib boradi). Bo'sh bo'lsa `.env` dagi DOMAIN dan;
# ikkalasi ham bo'lmasa tugma chiqmaydi (kod xatning o'zidan belgilab nusxalanadi).
PUBLIC_BASE_URL = (os.getenv('PUBLIC_BASE_URL') or (f"https://{os.getenv('DOMAIN')}" if os.getenv('DOMAIN') else '')).rstrip('/')
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4o-mini')
# Uy vazifasini AI bilan oldindan baholash uchun alohida (kuchliroq) model; bo'sh bo'lsa OPENAI_MODEL ishlatiladi.
# Boshqa AI funksiyalar (AI test, IELTS) arzon modelda qoladi.
HOMEWORK_AI_MODEL = os.getenv('HOMEWORK_AI_MODEL', '')
# O'quvchi AI yordamchisi (xatoni tushuntirish, mashq): bir o'quvchiga kuniga nechta so'rov
STUDENT_AI_DAILY_LIMIT = int(os.getenv('STUDENT_AI_DAILY_LIMIT', '20'))
OPENAI_BASE_URL = os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1')
# IELTS Writing baholash uchun alohida (kuchliroq) model; bo'sh bo'lsa OPENAI_MODEL ishlatiladi
OPENAI_WRITING_MODEL = os.getenv('OPENAI_WRITING_MODEL', '')
# Har o'qituvchiga oylik AI sarfi chegarasi (USD, taxminiy; test yaratish + uy vazifasi tekshiruvi + imtihon Writing). 0 = o'chiq.
# Sarf `AiUsage` jadvalida; chegaradan oshsa keyingi AI chaqiruvlari oy oxirigacha rad etiladi (apps/quizzes/ai_usage.py).
AI_TEACHER_MONTHLY_USD_CAP = float(os.getenv('AI_TEACHER_MONTHLY_USD_CAP', '5'))
# Model narxlarini almashtirish (USD / 1 mln token), masalan {"gpt-4o-mini": [0.15, 0.6]}; bo'sh = standart jadval (ai_usage.DEFAULT_PRICES)
AI_PRICES = {}
OPENAI_TIMEOUT = 180                                                       # soniya (bitta so'rov)
OPENAI_MAX_OUTPUT_TOKENS = int(os.getenv('OPENAI_MAX_OUTPUT_TOKENS', '8192'))
# Listening (audio) bo'limlari: AI skript yozadi, OpenAI ovoz sintezi uni mp3 qiladi (har gapiruvchiga alohida ovoz)
OPENAI_TTS_MODEL = os.getenv('OPENAI_TTS_MODEL', 'tts-1')
# Ovozdan matn (Speaking uy vazifasi): `whisper-1` so'zlar vaqtini ham beradi (ravonlik/pauza hisobi); `gpt-4o-mini-transcribe` ham mumkin
OPENAI_STT_MODEL = os.getenv('OPENAI_STT_MODEL', 'whisper-1')
OPENAI_TTS_VOICES = [v.strip() for v in os.getenv('OPENAI_TTS_VOICES', 'alloy,onyx,nova,shimmer').split(',') if v.strip()]
AI_EXAM_AUDIO_MAX_CHARS = 9000                                              # bitta audio bo'lim skriptining yuqori chegarasi
AI_EXAM_MAX_QUESTIONS = 80                                                  # bitta testdagi savollar yuqori chegarasi
AI_EXAM_MATERIAL_CHARS = 40000                                              # materialdan AI'ga beriladigan matn uzunligi
AI_EXAM_JUDGE = os.getenv('AI_EXAM_JUDGE', '1').lower() not in ('0', 'false', 'no', 'off')  # har bo'limdan keyin AI tekshiruvi
AI_EXAM_JUDGE_CHARS = 8000                                                  # tekshiruvchiga beriladigan manba matn uzunligi
AI_EXAM_RULES_CHARS = 15000                                                 # qoidalar hujjatidan olinadigan matn uzunligi

# Web Push (ilova/tab yopiq bo'lganda ham bildirishnoma) — apps/notifications.
# DIQQAT: pastdagi kalitlar faqat DEV/TEST uchun (bir marta generatsiya
# qilingan, haqiqiy foydalanuvchiga hech qachon push yuborilmagan juftlik).
# PROD'da albatta o'z kalitingizni generatsiya qilib, env orqali bering:
#   python -c "from py_vapid import Vapid02; v=Vapid02(); v.generate_keys()"
VAPID_PUBLIC_KEY = os.getenv(
    'VAPID_PUBLIC_KEY',
    'BIPfv2YHJvtqG4Bza0u2VeOKl2PSX7SMOFIld5S-IWnilx1G6LiUjz9qSH7_3Rgp0D1hl6v3zBQ0T3JWO58gOLo',
)
VAPID_PRIVATE_KEY = os.getenv(
    'VAPID_PRIVATE_KEY',
    '-----BEGIN PRIVATE KEY-----\n'
    'MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgVOCUCEb8935Xkyff\n'
    'A5Sk3WURt3/fjnGyoG6PblJ+OayhRANCAASD379mByb7ahuAc2tLtlXjipdj0l+0\n'
    'jDhSJXeUviFp4pcdRui4lI8/akh+/90YKdA9YZer98wUNE9yVjufIDi6\n'
    '-----END PRIVATE KEY-----\n',
)
# Push protokoli talabi — muammo bo'lsa push xizmati shu manzilga yozadi
VAPID_CLAIM_EMAIL = os.getenv('VAPID_CLAIM_EMAIL', 'mailto:admin@thesofmebel.uz')

# Mobil push (FCM) — PUSH-BACKEND.md. Sozlanmasa (bo'sh yoki fayl mavjud
# emas) mobil push jim o'chiriladi — Web Push'ga ta'sir qilmaydi.
GOOGLE_APPLICATION_CREDENTIALS = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', '')

# Google / Apple bilan kirish: ruxsat etilgan client ID'lar (vergul bilan). Bo'sh bo'lsa o'sha provayder 503 beradi.
GOOGLE_CLIENT_IDS = [item.strip() for item in os.getenv('GOOGLE_CLIENT_IDS', '').split(',') if item.strip()]
# Google Forms'dan to'g'ri javoblar bilan import (forma egasi Google bilan ulanadi; apps/quizzes/google_forms_api.py).
# Google Cloud > OAuth 2.0 "Web" client: ruxsat etilgan yo'naltirish manzili = GOOGLE_FORMS_REDIRECT_URI. Kalit yo'q bo'lsa tugma ko'rinmaydi.
GOOGLE_FORMS_CLIENT_ID = os.getenv('GOOGLE_FORMS_CLIENT_ID', '')
GOOGLE_FORMS_CLIENT_SECRET = os.getenv('GOOGLE_FORMS_CLIENT_SECRET', '')
GOOGLE_FORMS_REDIRECT_URI = os.getenv('GOOGLE_FORMS_REDIRECT_URI', 'https://backend.yolup.uz/api/v1/quizzes/google-forms/callback/')
APPLE_CLIENT_IDS = [item.strip() for item in os.getenv('APPLE_CLIENT_IDS', '').split(',') if item.strip()]
FCM_PROJECT_ID = os.getenv('FCM_PROJECT_ID', '')

# 'uz' — manba til: kodda yozilgan xato/tekshiruv matnlarining o'zi shu (izoh
# yozilmagan bo'lsa ham gettext ularni "tarjima kerak emas" deb qabul qiladi).
# Frontend `Accept-Language: ru`/`en` yuborsa, LocaleMiddleware navbatdagi
# so'rov uchun mos tilni yoqadi (2026-09-06, ko'p tillik qo'llab-quvvatlash).
LANGUAGE_CODE = 'uz'
LANGUAGES = [
    ('uz', "O'zbekcha"),
    ('ru', 'Русский'),
    ('en', 'English'),
]
LOCALE_PATHS = [BASE_DIR / 'locale']
TIME_ZONE = os.getenv('TIME_ZONE', 'Asia/Tashkent')
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
# Domen ma'lum bo'lsa rasm manzillari HAMMA javobda to'liq (`https://<domen>/media/...`): WebSocket va ichma-ich obyektlarda
# so'rov konteksti yo'q, u yerda `/media/...` qaytib, mobil ilovada avatar ko'rinmasdi (2026-12-19)
MEDIA_URL = f'{PUBLIC_BASE_URL}/media/' if PUBLIC_BASE_URL else 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ─── Logging — konsol + FAYLLAR (logs/ papkasi, rotatsiya bilan) ───
#   logs/app.log     — barcha INFO+ (so'rovlar, servislar)
#   logs/errors.log  — faqat WARNING/ERROR (tez diagnostika uchun)
#   logs/access.log  — har bir HTTP so'rov (apps.core.access_log), sekin so'rovlar WARNING
# Har fayl 5 MB gacha, 5 tadan zaxira (jami ~50 MB chegara).
LOG_DIR = BASE_DIR / 'logs'
LOG_DIR.mkdir(exist_ok=True)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'app': {
            'format': '{asctime} {levelname} [{name}] {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'app'},
        'file_app': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': str(LOG_DIR / 'app.log'),
            'maxBytes': 5 * 1024 * 1024,
            'backupCount': 5,
            'encoding': 'utf-8',
            'formatter': 'app',
            'level': 'INFO',
        },
        'file_access': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': str(LOG_DIR / 'access.log'),
            'maxBytes': 20 * 1024 * 1024,
            'backupCount': 10,
            'encoding': 'utf-8',
            'formatter': 'app',
            'level': 'INFO',
        },
        'file_errors': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': str(LOG_DIR / 'errors.log'),
            'maxBytes': 5 * 1024 * 1024,
            'backupCount': 5,
            'encoding': 'utf-8',
            'formatter': 'app',
            'level': 'WARNING',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file_app', 'file_errors'],
            'level': 'INFO',
        },
        'django.request': {
            'handlers': ['console', 'file_app', 'file_errors'],
            'level': 'WARNING',
            'propagate': False,
        },
        'apps': {
            'handlers': ['console', 'file_app', 'file_errors'],
            'level': 'INFO',
            'propagate': False,
        },
        'apps.access': {
            # konsolga emas (docker log shovqini): alohida fayl; sekin/xato so'rovlar errors.log ga ham
            'handlers': ['file_access', 'file_errors'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# Xato kuzatuvi (Sentry, apps/core/sentry.py): `SENTRY_DSN` bo'sh bo'lsa o'chiq. Testlar hech qachon Sentry'ga yubormaydi.
if 'test' not in _sys.argv:
    from apps.core.sentry import init_sentry

    init_sentry(os.environ)
