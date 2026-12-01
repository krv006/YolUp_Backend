"""AI sarfini hisobga olish va o'qituvchi uchun oylik chegara (2026-12-01).

- Har muvaffaqiyatli AI chaqiruvi `AiUsage` jadvaliga yoziladi (token + taxminiy USD).
- `with usage_scope(user, 'quiz', ref): ...` ichidagi chaqiruvlar shu foydalanuvchi hisobiga yoziladi. O'qituvchi hisobiga yozilgan
  sarf (test yaratish, uy vazifasi tekshiruvi) oylik chegaradan oshsa, keyingi AI chaqiruvi `AIBudgetError` bilan rad etiladi
  (`settings.AI_TEACHER_MONTHLY_USD_CAP`, 0 = o'chiq). Tekshiruv chaqiruvdan OLDIN: oshib ketish ko'pi bilan bitta chaqiruv narxicha.
- Narxlar — OpenAI ro'yxat narxlari (USD / 1 mln token), taxminiy; to'g'ri narxni `settings.AI_PRICES` bilan almashtiring.
  Hisobotdagi USD — byudjet nazorati uchun baho, hisob-faktura emas.
"""
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

logger = logging.getLogger('apps')

# (kirish, chiqish) USD / 1 mln token. Model nomi prefiks bo'yicha (eng uzunidan) qidiriladi: "gpt-4o-mini-2024-07-18" -> "gpt-4o-mini".
DEFAULT_PRICES = {
    'gpt-4o-mini': (0.15, 0.60),
    'gpt-4o': (2.50, 10.00),
    'gpt-4.1-nano': (0.10, 0.40),
    'gpt-4.1-mini': (0.40, 1.60),
    'gpt-4.1': (2.00, 8.00),
    'gpt-5-nano': (0.05, 0.40),
    'gpt-5-mini': (0.25, 2.00),
    'gpt-5': (1.25, 10.00),
}
UNKNOWN_MODEL_PRICE = (2.50, 10.00)  # bilinmagan model: ehtiyot uchun qimmatroq narx
TTS_USD_PER_MILLION_CHARS = 15.0     # tts-1
STT_USD_PER_MINUTE = 0.006           # whisper-1

CAPPED_FEATURES = ('quiz', 'homework', 'exam')  # o'qituvchi hisobiga yoziladigan turlar

_scope: ContextVar = ContextVar('ai_usage_scope', default=None)


class AIBudgetError(Exception):
    """Oylik AI chegarasi tugagan (`llm.LLMError` ga aylantiriladi)."""


def _prices() -> dict:
    return {**DEFAULT_PRICES, **{k: tuple(v) for k, v in (getattr(settings, 'AI_PRICES', None) or {}).items()}}


def price_for(model: str) -> tuple:
    model = (model or '').lower()
    table = _prices()
    for name in sorted(table, key=len, reverse=True):
        if model.startswith(name):
            return table[name]
    return UNKNOWN_MODEL_PRICE


def cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> Decimal:
    price_in, price_out = price_for(model)
    return Decimal(str(round((prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000, 6)))


@contextmanager
def usage_scope(user, feature: str, ref: str = ''):
    """Ichidagi AI chaqiruvlari `user` hisobiga yoziladi. `user=None` — hisobi yo'q (faqat umumiy jurnal)."""
    token = _scope.set({'user_id': getattr(user, 'pk', None), 'role': getattr(user, 'role', ''), 'feature': feature, 'ref': str(ref)[:64]})
    try:
        yield
    finally:
        _scope.reset(token)


def cap_usd() -> Decimal:
    return Decimal(str(getattr(settings, 'AI_TEACHER_MONTHLY_USD_CAP', 0) or 0))


def month_start():
    now = timezone.localtime()
    return timezone.make_aware(datetime(now.year, now.month, 1))


def month_spent(user_id) -> Decimal:
    from .models import AiUsage

    total = AiUsage.objects.filter(user_id=user_id, created_at__gte=month_start(), feature__in=CAPPED_FEATURES).aggregate(s=Sum('cost_usd'))['s']
    return total or Decimal('0')


def check_budget() -> None:
    """Joriy scope o'qituvchi hisobiga bo'lsa va oylik chegara tugagan bo'lsa — `AIBudgetError`."""
    scope = _scope.get()
    cap = cap_usd()
    if not cap or scope is None or not scope['user_id'] or scope['feature'] not in CAPPED_FEATURES:
        return
    spent = month_spent(scope['user_id'])
    if spent >= cap:
        raise AIBudgetError(f'Oylik AI limiti tugadi (${spent:.2f} / ${cap:.2f}).')


def _write(model: str, prompt_tokens: int, completion_tokens: int, cost: Decimal) -> None:
    from .models import AiUsage

    scope = _scope.get() or {}
    try:
        AiUsage.objects.create(
            user_id=scope.get('user_id'), feature=scope.get('feature') or 'other', model=(model or '')[:60], ref=scope.get('ref', ''),
            prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=prompt_tokens + completion_tokens, cost_usd=cost,
        )
    except Exception:  # noqa: BLE001 — hisob yuritish AI ishini buzmasin
        logger.exception('AI sarfini yozib bo\'lmadi')


def record(model: str, usage: dict) -> None:
    """Muvaffaqiyatli chat chaqiruvi (`usage` — OpenAI javobidagi `usage`)."""
    prompt = usage.get('prompt_tokens') if isinstance(usage.get('prompt_tokens'), int) else 0
    completion = usage.get('completion_tokens') if isinstance(usage.get('completion_tokens'), int) else 0
    _write(model, prompt, completion, cost_usd(model, prompt, completion))


def record_flat(model: str, cost: Decimal) -> None:
    """Tokensiz xizmat (ovoz yaratish, ovozni matnga aylantirish): narx bevosita."""
    _write(model, 0, 0, Decimal(str(round(cost, 6))))
