"""Google Forms'dan TO'G'RI JAVOBLAR bilan import (rasmiy Forms API + forma egasining Google bilan ulanishi, 2026-12-01).

Nega kerak: ochiq (to'ldirish) sahifada Google javob kalitini hech qachon bermaydi (`google_forms_scrape`). Javoblarni faqat forma egasi
o'z Google hisobi bilan kirganda ko'rish mumkin. Oqim:
  1. O'qituvchi formaning TAHRIRLASH havolasini (`.../forms/d/<id>/edit`) beradi — Forms API haqiqiy forma id'sini talab qiladi,
     ochiq havoladagi (`/d/e/...`) id mos kelmaydi.
  2. Front-end tasodifiy `nonce` yaratadi; `POST /quizzes/google-forms/connect/ {url, nonce}` -> Google ruxsat sahifasi (faqat o'qish:
     `forms.body.readonly`) alohida oynada (popup) ochiladi.
  3. Google -> `GET /quizzes/google-forms/callback/`: kodni tokenga almashtiramiz, formani o'qiymiz, natijani (yoki xatoni) `nonce` ostida
     keshga 30 daqiqaga qo'yamiz. Token SAQLANMAYDI. Oyna yopiladi.
  4. Front-end `GET /quizzes/google-forms/result/<nonce>/` ni natija chiqquncha so'raydi (`pending` -> `ready` | `error`), keyin
     `POST` bilan qoralama test yaratadi. (Oynalar orasida `postMessage`ga tayanmaymiz: Google sahifalari oyna aloqasini uzadi.)

Kalitlar: `GOOGLE_FORMS_CLIENT_ID` / `GOOGLE_FORMS_CLIENT_SECRET` (Google Cloud > OAuth 2.0 Web client; qadamlar `GOOGLE_FORM_ULASH_YORIQNOMA.md`).
"""
import logging
import re
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

logger = logging.getLogger('apps')

SCOPE = 'https://www.googleapis.com/auth/forms.body.readonly'
AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
FORMS_URL = 'https://forms.googleapis.com/v1/forms/{form_id}'
STATE_SALT = 'google-forms-import'
STATE_MAX_AGE = 600       # soniya: ruxsat sahifasida o'tkaziladigan vaqt
RESULT_TTL = 30 * 60      # natija keshda turadigan vaqt
_TIMEOUT = 15

# /forms/d/<id>/edit (yoki /viewform, /prefill ...) — lekin /forms/d/e/<ochiq id>/... EMAS
_EDIT_URL_RE = re.compile(r'docs\.google\.com/forms/(?:u/\d+/)?d/(?!e/)([A-Za-z0-9_-]{20,})')

_TYPES = {'RADIO': 'single', 'DROP_DOWN': 'single', 'CHECKBOX': 'multiple'}
_IGNORED_ITEMS = ('pageBreakItem', 'textItem', 'imageItem', 'videoItem')


def enabled() -> bool:
    return bool(settings.GOOGLE_FORMS_CLIENT_ID and settings.GOOGLE_FORMS_CLIENT_SECRET)


def redirect_uri() -> str:
    return settings.GOOGLE_FORMS_REDIRECT_URI


def form_id_from_url(url: str) -> str:
    match = _EDIT_URL_RE.search((url or '').strip())
    if not match:
        raise ValidationError({'url': _(
            "Formaning TAHRIRLASH havolasini kiriting: formani oching va brauzer manzilidan nusxalang "
            "(docs.google.com/forms/d/.../edit). Ochiq to'ldirish havolasi (/forms/d/e/...) bu yo'lda ishlamaydi.")})
    return match.group(1)


def authorize_url(*, user, form_id: str, nonce: str) -> str:
    state = signing.dumps({'u': str(user.pk), 'f': form_id, 'n': nonce}, salt=STATE_SALT)
    query = urlencode({
        'client_id': settings.GOOGLE_FORMS_CLIENT_ID, 'redirect_uri': redirect_uri(), 'response_type': 'code', 'scope': SCOPE,
        'access_type': 'online', 'include_granted_scopes': 'true', 'state': state, 'prompt': 'select_account',
    })
    return f'{AUTH_URL}?{query}'


def read_state(state: str) -> dict:
    try:
        return signing.loads(state or '', salt=STATE_SALT, max_age=STATE_MAX_AGE)
    except signing.BadSignature:
        raise ValidationError({'state': _("Ulanish muddati tugagan yoki noto'g'ri. Qaytadan urinib ko'ring.")})


def exchange_code(code: str) -> str:
    try:
        response = requests.post(TOKEN_URL, data={
            'code': code, 'client_id': settings.GOOGLE_FORMS_CLIENT_ID, 'client_secret': settings.GOOGLE_FORMS_CLIENT_SECRET,
            'redirect_uri': redirect_uri(), 'grant_type': 'authorization_code',
        }, timeout=_TIMEOUT)
    except requests.RequestException as exc:
        raise ValidationError({'detail': _("Google'ga ulanib bo'lmadi: %(e)s") % {'e': exc}}) from exc
    token = response.json().get('access_token') if response.status_code == 200 else None
    if not token:
        logger.warning('Google token olinmadi: %s %s', response.status_code, response.text[:200])
        raise ValidationError({'detail': _("Google ruxsatni tasdiqlamadi. Qaytadan urinib ko'ring.")})
    return token


def fetch_form(form_id: str, token: str) -> dict:
    try:
        response = requests.get(FORMS_URL.format(form_id=form_id), headers={'Authorization': f'Bearer {token}'}, timeout=_TIMEOUT)
    except requests.RequestException as exc:
        raise ValidationError({'detail': _("Google Forms'ga ulanib bo'lmadi: %(e)s") % {'e': exc}}) from exc
    if response.status_code in (403, 404):
        raise ValidationError({'url': _(
            "Forma topilmadi yoki unga kirish huquqingiz yo'q. Formani ochgan (egasi yoki tahrirlovchi) Google hisobingiz bilan kiring.")})
    if response.status_code >= 400:
        logger.warning('Forms API xato: %s %s', response.status_code, response.text[:200])
        raise ValidationError({'detail': _("Google Forms formani bermadi (%(c)s). Birozdan keyin urinib ko'ring.") % {'c': response.status_code}})
    return response.json()


def convert(form: dict) -> dict:
    """Forms API javobini boshqa importlar bilan bir xil preview'ga aylantiradi: `{title, description, questions, warnings}`.
    To'g'ri javoblar `grading.correctAnswers` dan; belgilanmagan savol `answer_not_detected` ogohlantirishi bilan keladi."""
    info = form.get('info') or {}
    questions, warnings, number = [], [], 0
    for item in form.get('items') or []:
        if any(key in item for key in _IGNORED_ITEMS):
            continue
        question = (item.get('questionItem') or {}).get('question')
        if question is None:  # savollar guruhi (grid) va boshqalar
            number += 1
            warnings.append({'question_number': number, 'reason': 'unsupported_type'})
            continue
        number += 1
        choice = question.get('choiceQuestion')
        mapped = _TYPES.get((choice or {}).get('type'))
        if not mapped:
            warnings.append({'question_number': number, 'reason': 'unsupported_type'})
            continue
        texts = [(o.get('value') or '').strip() for o in choice.get('options') or [] if not o.get('isOther')]
        texts = [t for t in texts if t]
        if len(texts) < 2:
            warnings.append({'question_number': number, 'reason': 'not_enough_options'})
            continue
        correct = {(a.get('value') or '').strip() for a in ((question.get('grading') or {}).get('correctAnswers') or {}).get('answers') or []}
        options = [{'text': t, 'is_correct': t in correct, 'order': i} for i, t in enumerate(texts)]
        if not any(o['is_correct'] for o in options):
            warnings.append({'question_number': number, 'reason': 'answer_not_detected'})
        questions.append({'type': mapped, 'text': (item.get('title') or '').strip(), 'order': len(questions), 'options': options})
    return {'title': (info.get('title') or info.get('documentTitle') or '').strip()[:200], 'description': '', 'questions': questions,
            'warnings': warnings}


_NONCE_RE = re.compile(r'^[A-Za-z0-9_-]{20,64}$')


def valid_nonce(nonce) -> str:
    if not isinstance(nonce, str) or not _NONCE_RE.match(nonce):
        raise ValidationError({'nonce': _("Noto'g'ri kalit.")})
    return nonce


def store_result(user_id, nonce: str, *, preview=None, error: str = '') -> None:
    cache.set(f'gforms:{nonce}', {'user': str(user_id), 'preview': preview, 'error': error}, RESULT_TTL)


def load_result(user_id, nonce: str) -> dict:
    """`{'status': 'pending'}` (hali tayyor emas) | `{'status': 'error', 'error'}` | `{'status': 'ready', 'preview'}`."""
    data = cache.get(f'gforms:{valid_nonce(nonce)}')
    if data is None:
        return {'status': 'pending'}
    if data['user'] != str(user_id):
        raise ValidationError({'detail': _("Natija topilmadi.")})
    if data['error']:
        return {'status': 'error', 'error': data['error']}
    return {'status': 'ready', 'preview': data['preview']}
