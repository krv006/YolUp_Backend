"""OpenAI-mos (Chat Completions) til modeliga oddiy HTTP chaqiruv.

Faqat JSON rejimida ishlaydi: `chat_json` doim `dict` qaytaradi yoki `LLMError`. Tashqi SDK kerak emas
(`requests` bor). Xatolar ikkiga bo'linadi:
  - doimiy (`permanent=True`): kalit noto'g'ri, hisobda mablag'/limit yo'q, so'rov rad etilgan — qayta urinish foydasiz;
  - vaqtincha: tarmoq, 5xx, band xizmat (429 "rate limit"), noto'g'ri JSON — keyinroq qayta uriniladi.
"""
import base64
import json
import logging
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal

import requests
from django.conf import settings

from apps.core.text import map_text, xml_safe

from . import ai_usage
from .tc_client import TestCreatorError

logger = logging.getLogger('apps')

_JSON_RETRIES = 1  # noto'g'ri JSON bo'lsa shuncha marta tuzatish so'raymiz


class LLMError(TestCreatorError):
    pass


def _check_budget() -> None:
    """O'qituvchining oylik AI chegarasi tugagan bo'lsa — doimiy xato (qayta urinish foydasiz, oy boshigacha)."""
    try:
        ai_usage.check_budget()
    except ai_usage.AIBudgetError as exc:
        logger.warning('%s', exc)
        raise LLMError("Oylik AI limiti tugadi. Keyingi oyning 1-sanasida tiklanadi yoki administratorga murojaat qiling.", permanent=True) from exc


def enabled() -> bool:
    return bool(getattr(settings, 'OPENAI_API_KEY', ''))


def _strip_fences(text: str) -> str:
    cleaned = (text or '').strip()
    cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
    return re.sub(r'\s*```$', '', cleaned).strip()


def _error_message(response: requests.Response) -> tuple:
    try:
        body = response.json()
    except ValueError:
        return '', ''
    body = body.get('error') if isinstance(body, dict) else body
    if not isinstance(body, dict):  # OpenAI-mos boshqa xizmat: `{"error": "matn"}`
        return '', str(body or '')[:300]
    return str(body.get('code') or body.get('type') or ''), str(body.get('message') or '')[:300]


_usage_box: ContextVar = ContextVar('llm_usage_box', default=None)


@contextmanager
def track_usage():
    """`with llm.track_usage() as usage:` — ichidagi hamma `chat_json` chaqiruvlarining token sarfini yig'adi
    (`calls`, `prompt_tokens`, `completion_tokens`, `total_tokens`); qayta urinishlar ham hisobga olinadi (ular ham pullik)."""
    box = {'calls': 0, 'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}
    token = _usage_box.set(box)
    try:
        yield box
    finally:
        _usage_box.reset(token)


def _record_usage(body: dict) -> None:
    box = _usage_box.get()
    if box is None:
        return
    usage = body.get('usage') or {}
    box['calls'] += 1
    for key in ('prompt_tokens', 'completion_tokens', 'total_tokens'):
        value = usage.get(key)
        box[key] += value if isinstance(value, int) else 0


def _post(messages: list, max_tokens: int, model: str = '') -> dict:
    url = settings.OPENAI_BASE_URL.rstrip('/') + '/chat/completions'
    payload = {
        'model': model or settings.OPENAI_MODEL, 'messages': messages,
        'response_format': {'type': 'json_object'}, 'max_completion_tokens': max_tokens,
    }
    _check_budget()
    try:
        response = requests.post(
            url, json=payload, timeout=settings.OPENAI_TIMEOUT,
            headers={'Authorization': f'Bearer {settings.OPENAI_API_KEY}'},
        )
    except requests.RequestException as exc:
        raise LLMError(f"AI xizmatiga ulanib bo'lmadi: {exc}") from exc
    status = response.status_code
    if status == 200:
        try:
            body = response.json()
        except ValueError as exc:
            raise LLMError("AI xizmati yaroqsiz javob berdi.") from exc
        if not isinstance(body, dict):
            raise LLMError("AI xizmati yaroqsiz javob berdi.")
        _record_usage(body)
        ai_usage.record(payload['model'], body.get('usage') or {})
        return body
    code, message = _error_message(response)
    if status in (401, 403):
        raise LLMError("AI kaliti noto'g'ri yoki ruxsat yo'q (OPENAI_API_KEY).", permanent=True)
    if status == 429 and code in ('insufficient_quota', 'billing_not_active'):
        raise LLMError("AI hisobida mablag' yoki limit tugagan (OpenAI billing/quota).", permanent=True)
    if status == 404:
        raise LLMError(f"AI modeli topilmadi yoki hisobingizda ochiq emas: {payload['model']}.", permanent=True)
    if status == 400:
        raise LLMError(f"AI so'rovni rad etdi: {message}", permanent=True)
    raise LLMError(f'AI xizmati vaqtincha javob bermadi ({status}) {message}'.strip())


def speech(text: str, voice: str) -> bytes:
    """Matnni ovozga aylantiradi (OpenAI `/audio/speech`), mp3 baytlarini qaytaradi. Xato turlari `chat_json` bilan bir xil."""
    url = settings.OPENAI_BASE_URL.rstrip('/') + '/audio/speech'
    payload = {'model': settings.OPENAI_TTS_MODEL, 'input': text, 'voice': voice, 'response_format': 'mp3'}
    _check_budget()
    try:
        response = requests.post(
            url, json=payload, timeout=settings.OPENAI_TIMEOUT,
            headers={'Authorization': f'Bearer {settings.OPENAI_API_KEY}'},
        )
    except requests.RequestException as exc:
        raise LLMError(f"Ovoz xizmatiga ulanib bo'lmadi: {exc}") from exc
    status = response.status_code
    if status == 200 and response.content:
        ai_usage.record_flat(settings.OPENAI_TTS_MODEL, Decimal(len(text)) * Decimal(str(ai_usage.TTS_USD_PER_MILLION_CHARS)) / 1_000_000)
        return response.content
    code, message = _error_message(response)
    if status in (401, 403):
        raise LLMError("AI kaliti noto'g'ri yoki ovoz yaratishga ruxsat yo'q (OPENAI_API_KEY).", permanent=True)
    if status == 429 and code in ('insufficient_quota', 'billing_not_active'):
        raise LLMError("AI hisobida mablag' yoki limit tugagan (OpenAI billing/quota).", permanent=True)
    if status == 404:
        raise LLMError(f"Ovoz modeli topilmadi yoki hisobingizda ochiq emas: {settings.OPENAI_TTS_MODEL}.", permanent=True)
    if status == 400:
        raise LLMError(f"Ovoz so'rovi rad etildi: {message}", permanent=True)
    raise LLMError(f'Ovoz xizmati vaqtincha javob bermadi ({status}) {message}'.strip())


def transcribe(data: bytes, filename: str, *, language: str = '') -> dict:
    """Ovozni matnga aylantiradi (OpenAI `/audio/transcriptions`). `whisper-1` bo'lsa so'zlar vaqti ham keladi.
    Qaytaradi: {'text', 'duration', 'words': [{'word','start','end'}], 'segments': [{'avg_logprob','no_speech_prob'}]}.
    Xato turlari `chat_json` bilan bir xil (doimiy xatoda qayta urinish foydasiz)."""
    model = settings.OPENAI_STT_MODEL
    url = settings.OPENAI_BASE_URL.rstrip('/') + '/audio/transcriptions'
    fields = {'model': model}
    _check_budget()
    if language:
        fields['language'] = language
    if model.startswith('whisper'):  # faqat whisper batafsil (so'z va bo'lak vaqtlari) javob beradi
        fields['response_format'] = 'verbose_json'
        fields['timestamp_granularities[]'] = ['word', 'segment']
    else:
        fields['response_format'] = 'json'
    try:
        response = requests.post(
            url, data=fields, files={'file': (filename, data)}, timeout=settings.OPENAI_TIMEOUT,
            headers={'Authorization': f'Bearer {settings.OPENAI_API_KEY}'},
        )
    except requests.RequestException as exc:
        raise LLMError(f"Ovozni matnga aylantirish xizmatiga ulanib bo'lmadi: {exc}") from exc
    status = response.status_code
    if status == 200:
        try:
            body = response.json()
        except ValueError as exc:
            raise LLMError("Ovozni matnga aylantirish yaroqsiz javob berdi.") from exc
        minutes = float(body.get('duration') or 0) / 60
        ai_usage.record_flat(model, Decimal(str(minutes)) * Decimal(str(ai_usage.STT_USD_PER_MINUTE)))
        return {
            'text': str(body.get('text') or '').strip(), 'duration': body.get('duration'),
            'words': [w for w in body.get('words') or [] if isinstance(w, dict)],
            'segments': [s for s in body.get('segments') or [] if isinstance(s, dict)],
        }
    code, message = _error_message(response)
    if status in (401, 403):
        raise LLMError("AI kaliti noto'g'ri yoki ovozni matnga aylantirishga ruxsat yo'q (OPENAI_API_KEY).", permanent=True)
    if status == 429 and code in ('insufficient_quota', 'billing_not_active'):
        raise LLMError("AI hisobida mablag' yoki limit tugagan (OpenAI billing/quota).", permanent=True)
    if status == 404:
        raise LLMError(f"Ovoz tanish modeli topilmadi yoki hisobingizda ochiq emas: {model}.", permanent=True)
    if status in (400, 413, 415):
        raise LLMError(f"Audio fayl qabul qilinmadi: {message}", permanent=True)
    raise LLMError(f'Ovoz tanish xizmati vaqtincha javob bermadi ({status}) {message}'.strip())


def chat_json(system: str, user: str, *, max_tokens: int = 0, images: tuple = (), model: str = '') -> dict:
    """Tizim va foydalanuvchi xabari bo'yicha JSON obyekt qaytaradi. `images` — [(mime, bytes), ...]:
    rasmlar matn bilan birga yuboriladi (modelning ko'rish imkoniyati kerak, masalan gpt-4o-mini)."""
    max_tokens = max_tokens or settings.OPENAI_MAX_OUTPUT_TOKENS
    content = user
    if images:
        content = [{'type': 'text', 'text': user}] + [
            {'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{base64.b64encode(data).decode()}'}}
            for mime, data in images
        ]
    messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': content}]
    last = ''
    for attempt in range(_JSON_RETRIES + 1):
        started = time.monotonic()
        body = _post(messages, max_tokens, model)
        try:
            choice = body['choices'][0]
            text = choice['message']['content']
            data = json.loads(_strip_fences(text))
            if not isinstance(data, dict):
                raise ValueError('JSON object expected')
            data = map_text(data, xml_safe)  # NUL yoki yarim emoji bazaga yozilmaydi
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            last = str(exc)
            if (body.get('choices') or [{}])[0].get('finish_reason') == 'length':
                last = 'javob uzunligi chegaradan oshib, qirqilib qoldi'
            messages = messages + [{
                'role': 'user',
                'content': 'Your previous response was not a valid, complete JSON object of the required shape. '
                           'Return ONLY the corrected JSON object.',
            }]
            continue
        logger.info('AI chaqiruvi: %s, %s ms, token %s', settings.OPENAI_MODEL,
                    int((time.monotonic() - started) * 1000), (body.get('usage') or {}).get('total_tokens'))
        return data
    raise LLMError(f"AI yaroqli javob bermadi: {last}")
