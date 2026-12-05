"""API hujjati (`/api/docs/`, `/api/schema/`) kimga ochiq.

Prodda sukut bo'yicha YOPIQ: butun API xaritasi hamma uchun ochiq bo'lmasin (2026-10-29 audit). Xodim (admin) `/admin/`
orqali kirgach ochiladi; hamma uchun ochiq qoldirish kerak bo'lsa (masalan test server) — `.env` da `API_DOCS_PUBLIC=1`.
Sozlama so'rov paytida o'qiladi (testlarda `override_settings` ishlaydi).
"""
from django.conf import settings
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission
from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


class SessionJWTScheme(SimpleJWTScheme):
    """Bizning `SessionJWTAuthentication` (SimpleJWT ustiga seans tekshiruvi) — Swagger'da "Authorize" (Bearer token) va qulf belgisi."""

    target_class = 'apps.accounts.authentication.SessionJWTAuthentication'
    name = 'jwtAuth'


class DocsAccess(BasePermission):
    def has_permission(self, request, view):
        return bool(settings.API_DOCS_PUBLIC or (request.user and request.user.is_authenticated and request.user.is_staff))


_access = {'permission_classes': [DocsAccess], 'authentication_classes': [SessionAuthentication]}

schema_view = SpectacularAPIView.as_view(**_access)
swagger_view = SpectacularSwaggerView.as_view(url_name='schema', **_access)


# ── Bo'limlar (Swagger'dagi guruhlar) ──────────────────────────────────────────────────────────────────────
# drf-spectacular sukut bo'yicha tegni yo'lning birinchi bo'lagidan oladi — hamma narsa bitta `v1` guruhiga tushardi.
# Shu ro'yxat tartibida bo'limlar ko'rinadi. (nom, tavsif, [yo'l prefikslari]) — prefikslar `/api/` dan keyingi qism;
# eng aniq (uzun) prefiks yutadi, shuning uchun tartib muhim emas.
SECTIONS = [
    ("Kirish va ro'yxatdan o'tish", "Login, token, ro'yxatdan o'tish, parol tiklash, telefon/email tasdiqlash, 2FA, Google/Apple, rol almashtirish",
     ['v1/auth/login', 'v1/auth/logout', 'v1/auth/token', 'v1/auth/register', 'v1/auth/social', 'v1/auth/password',
      'v1/auth/phone', 'v1/auth/email', 'v1/auth/2fa', 'v1/auth/username-available', 'v1/auth/switch', 'v1/auth/switch-role']),
    ("Profil va seanslar", "O'z profilim, statistika, faol seanslar, kirish tarixi",
     ['v1/auth/me', 'v1/auth/sessions', 'v1/auth/logins', 'v1/auth/users']),
    ("Ota-ona va farzand", "Farzand qo'shish, bog'lanish so'rovlari, roziliklar, bog'langan akkauntlar",
     ['v1/auth/children', 'v1/auth/links', 'v1/auth/consents', 'v1/auth/account-links']),
    ("O'qituvchilar", "O'qituvchilar ro'yxati, sertifikatlari va reytingi", ['v1/auth/teachers']),
    ("Guruhlar (kurslar)", "Guruh yaratish, a'zolar, taklif havolasi, to'lovlar", ['v1/courses']),
    ("Klublar", "Klub yaratish, a'zolik va klub darslari", ['v1/clubs']),
    ("Darslar va jadval", "Dars rejalash, yakunlash, yozuv (video), jadval", ['v1/lessons', 'v1/schedule']),
    ("Davomat", "Davomat va uning hisobotlari", ['v1/attendance']),
    ("Jonli dars", "LiveKit token, mikrofon/kamera boshqaruvi, diqqat nazorati", ['v1/live']),
    ("Ovozli xonalar", "Ovozli xonalar", ['v1/voice-rooms']),
    ("Doska", "Interaktiv doska va uning PDF'i", ['v1/board']),
    ("Chat", "Xonalar, xabarlar, fayllar, kanallar", ['v1/chat']),
    ("Uy vazifasi", "Vazifa berish, topshirish, baholash, AI tekshiruvi", ['v1/homework']),
    ("Testlar va AI", "Test yaratish/import, urinishlar, AI bilan test, o'quvchi AI yordamchisi", ['v1/quizzes', 'v1/ai']),
    ("Imtihonlar", "IELTS/SAT kabi imtihonlar, bo'limlar, natijalar", ['v1/exams']),
    ("Materiallar", "Guruh va dars papkalari, fayllar", ['v1/materials']),
    ("Bildirishnomalar", "Bildirishnomalar, push obunalari", ['v1/notifications']),
    ("Statistika", "Analitika va bosh sahifa (dashboard)", ['v1/analytics', 'v1/dashboard']),
    ("Qidiruv", "Umumiy qidiruv", ['v1/search']),
    ("Yordam markazi", "Murojaatlar, FAQ, video qo'llanmalar", ['v1/support', 'v1/help']),
    ("Monitoring", "Server holati, mijoz salomatligi, bir nechta GET bitta so'rovda (batch)", ['v1/monitoring', 'health', 'v1/batch']),
    ("Admin: foydalanuvchilar", "Platforma admini: foydalanuvchilar, sertifikatlar, shikoyatlar", ['v1/admin']),
    ("Admin panel: umumiy", "Admin panel (stats): men, dashboard, bildirishnomalar, nishonlar",
     ['admin/v1/me', 'admin/v1/auth', 'admin/v1/dashboard', 'admin/v1/notifications', 'admin/v1/badges', 'admin/v1/batch']),
    ("Admin panel: tariflar va o'qituvchilar", "Tariflar, obunalar, o'qituvchi arizalari, demo o'qituvchilar",
     ['admin/v1/plans', 'admin/v1/teachers', 'admin/v1/teacher-applicants', 'admin/v1/demo-teachers']),
    ("Admin panel: murojaatlar va e'lonlar", "Murojaatlar, shikoyatlar, e'lonlar",
     ['admin/v1/support', 'admin/v1/complaints', 'admin/v1/announcements']),
    ("Admin panel: tizim", "Server holati, tarix, yozuvlar", ['admin/v1/system']),
]
OTHER = ('Boshqa', "Bo'limga kiritilmagan endpointlar")
# drf-spectacular avtomatik qo'ygan teglar — shular almashtiriladi; view'da qo'lda yozilgan (`@extend_schema(tags=...)`) teg saqlanadi
_AUTO_TAGS = {'v1', 'admin', 'health', 'api'}
_PREFIXES = sorted(((prefix, name) for name, _, prefixes in SECTIONS for prefix in prefixes), key=lambda item: -len(item[0]))


def section_for(path: str) -> str:
    rest = path.split('/api/', 1)[-1].strip('/')
    for prefix, name in _PREFIXES:
        if rest == prefix or rest.startswith(prefix + '/'):
            return name
    return OTHER[0]


def assign_sections(result, generator, request, public):
    """drf-spectacular POSTPROCESSING_HOOKS: har bir endpointga bo'lim tegini qo'yadi va bo'limlar tartibini belgilaydi."""
    used = set()
    for path, operations in (result.get('paths') or {}).items():
        for operation in operations.values():
            if not isinstance(operation, dict):
                continue
            tags = operation.get('tags') or []
            if not tags or set(tags) <= _AUTO_TAGS:
                operation['tags'] = tags = [section_for(path)]
            used.update(tags)
    known = [(name, description) for name, description, _ in SECTIONS] + [OTHER]
    ordered = [{'name': name, 'description': description} for name, description in known if name in used]
    ordered += [{'name': name} for name in sorted(used - {name for name, _ in known})]
    result['tags'] = ordered
    return result
