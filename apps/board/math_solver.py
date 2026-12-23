"""Matematik dvigatel (EduTech.docx: "Photomath uslubi") — SymPy asosida.

Formula matnini qabul qilib:
  - tenglamani yechadi (chiziqli/kvadrat uchun qadam-baqadam),
  - ifodani soddalashtiradi / ko'paytuvchilarga ajratadi,
  - natijani doskaga qo'yiladigan chiroyli (unicode) ko'rinishda qaytaradi.

XAVFSIZLIK: foydalanuvchi matni HECH QACHON `eval` qilinmaydi. SymPy'ning `parse_expr` i matnni `eval` qiladi, ya'ni
`__import__('os')...` serverda bajarilib ketardi. Shuning uchun parser faqat matnni Python yozuviga o'giradi
(`stringify_expr`), uning daraxtini esa `_build` o'zi quradi: faqat oq ro'yxatdagi amal va funksiyalar, atribut, indeks,
`lambda`, shart va h.k. yo'q. Server band bo'lib qolmasligi uchun daraja, faktorial va yoyiladigan hadlar soni amal
BAJARILISHIDAN OLDIN haqiqiy qiymat bo'yicha cheklanadi.
"""
import ast
import math
import operator

import sympy
from django.utils.translation import gettext as _
from sympy import Eq, Poly, Rational, factor, pretty, simplify, solve, sqrt
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    standard_transformations,
    stringify_expr,
)

from apps.core.text import clean_text

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)

MAX_LEN = 300
MAX_DIGITS = 30        # bitta sondagi raqamlar
MAX_EXPONENT = 100     # daraja ko'rsatkichi va ko'phad darajasi
MAX_RESULT_DIGITS = 1000
MAX_FACTORIAL = 50
MAX_TERMS = 500        # qavslar ochilganda chiqadigan hadlar soni
MAX_SOLVE_DEGREE = 20  # tenglama va integral: undan katta darajada SymPy daqiqalab ishlaydi

_FUNCTION_NAMES = (
    'sin', 'cos', 'tan', 'cot', 'sec', 'csc', 'asin', 'acos', 'atan', 'acot', 'sinh', 'cosh', 'tanh', 'coth',
    'asinh', 'acosh', 'atanh', 'log', 'ln', 'exp', 'sqrt', 'cbrt', 'root', 'Abs', 'sign', 'floor', 'ceiling',
    'factorial', 'factorial2', 'binomial', 'gamma', 'gcd', 'lcm', 'Min', 'Max', 'diff', 'integrate', 'limit',
    'expand', 'factor', 'simplify',
)
_CONSTANT_NAMES = ('pi', 'E', 'I', 'oo')
_BUILDER_NAMES = ('Symbol', 'Function', 'Integer', 'Float', 'Rational')  # parser o'zi yozadigan tugunlar
_NAMES = {name: getattr(sympy, name) for name in _FUNCTION_NAMES + _CONSTANT_NAMES + _BUILDER_NAMES}
_NAMES.update({'abs': sympy.Abs, 'max': sympy.Max, 'min': sympy.Min, 'pow': sympy.Pow})

_FACTORIALS = (sympy.factorial, sympy.factorial2, sympy.gamma)
_FORBIDDEN_CHARS = frozenset('_\'"`[]{}:;\\#@$')  # matematikada kerak emas, kod yozishda kerak
_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
              ast.Mod: operator.mod}


class MathError(ValueError):
    pass


def _unreadable() -> MathError:
    return MathError(_("Ifodani tushunolmadim. Formulani tekshirib qayta kiriting."))


def _too_big() -> MathError:
    return MathError(_('Ifoda juda katta: daraja, faktorial yoki sonlarni kichraytiring.'))


def _log10(value) -> float:
    """Son modulining o'nlik logarifmi (juda katta son uchun ham arzon); aniqlab bo'lmasa 0."""
    try:
        size = abs(value)
        return float(sympy.log(size, 10).evalf(10)) if size.is_nonzero else 0.0
    except (TypeError, ValueError, OverflowError, AttributeError):
        return 0.0


def _bounded(value, limit) -> bool:
    """`value` sonli bo'lsa modul bo'yicha `limit` dan oshmasligi kerak; o'zgaruvchili ifoda cheklanmaydi."""
    if not getattr(value, 'is_number', False):
        return True
    try:
        return bool(abs(value).evalf(10) <= limit)
    except TypeError:  # taqqoslab bo'lmaydi (nan, zoo)
        return False


def _terms(expr) -> int:
    """Qavslar ochilganda chiqishi mumkin bo'lgan hadlar soni (yuqori chegara)."""
    if expr.is_Add:
        return sum(_terms(a) for a in expr.args)
    if expr.is_Mul:
        return math.prod(_terms(a) for a in expr.args)
    if expr.is_Pow and expr.exp.is_Integer:
        base = _terms(expr.base)
        power = abs(int(expr.exp))
        return 1 if base == 1 else math.comb(power + base - 1, base - 1)
    return max((_terms(a) for a in expr.args), default=1)


def _degree(expr) -> int:
    """O'zgaruvchilar bo'yicha daraja (yuqori chegara)."""
    if expr.is_Symbol:
        return 1
    if expr.is_Add:
        return max(_degree(a) for a in expr.args)
    if expr.is_Mul:
        return sum(_degree(a) for a in expr.args)
    if expr.is_Pow:
        power = expr.exp
        return _degree(expr.base) * (abs(int(power)) if power.is_Integer else 1) + _degree(power)
    return max((_degree(a) for a in expr.args), default=0)


def _check_size(expr):
    if isinstance(expr, sympy.Expr) and expr.free_symbols and (_degree(expr) > MAX_EXPONENT or _terms(expr) > MAX_TERMS):
        raise _too_big()
    return expr


def _check_power(base, exponent) -> None:
    if not _bounded(exponent, MAX_EXPONENT):
        raise _too_big()
    if getattr(exponent, 'is_number', False) and getattr(base, 'is_number', False):
        if _log10(base) * float(abs(exponent).evalf(10)) > MAX_RESULT_DIGITS:
            raise _too_big()


def _check_call(func, args: list) -> None:
    if func in _FACTORIALS and not all(_bounded(a, MAX_FACTORIAL) for a in args):
        raise _too_big()
    if func is sympy.binomial and not all(_bounded(a, MAX_EXPONENT) for a in args):
        raise _too_big()
    if func is sympy.exp and args and not _bounded(args[0], MAX_RESULT_DIGITS):
        raise _too_big()
    if func is sympy.Pow and len(args) == 2:
        _check_power(*args)
    if func is sympy.root and len(args) >= 2 and getattr(args[1], 'is_number', False):
        if not args[1].is_nonzero:
            raise _unreadable()
        _check_power(args[0], 1 / args[1])
    if func is sympy.diff and not all(_bounded(a, MAX_EXPONENT) for a in args[1:]):
        raise _too_big()
    if func is sympy.integrate and args and isinstance(args[0], sympy.Expr) and _degree(args[0]) > MAX_SOLVE_DEGREE:
        raise _too_big()


def _build(node):
    """Parser yozgan daraxtdan SymPy ifodasi. Ro'yxatda yo'q har qanday tugun — xato."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str) or type(node.value) in (int, float):
            if len(str(node.value).strip()) > MAX_DIGITS and not str(node.value).isalpha():
                raise _too_big()
            return node.value
        raise _unreadable()
    if isinstance(node, ast.Name) and node.id in _NAMES:
        return _NAMES[node.id]
    if isinstance(node, ast.Tuple):
        return tuple(_build(item) for item in node.elts)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _build(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp):
        left, right = _build(node.left), _build(node.right)
        if isinstance(node.op, ast.Pow):
            _check_power(left, right)
            return _check_size(left ** right)
        if type(node.op) in _OPERATORS:
            return _check_size(_OPERATORS[type(node.op)](left, right))
        raise _unreadable()
    if isinstance(node, ast.Call) and not node.keywords:
        func = _build(node.func)
        if not callable(func):
            raise _unreadable()
        args = [_build(arg) for arg in node.args]
        _check_call(func, args)
        return _check_size(func(*args))
    raise _unreadable()


def _parse(text: str):
    if _FORBIDDEN_CHARS.intersection(text):
        raise _unreadable()
    try:
        code = stringify_expr(text, {}, dict(_NAMES), _TRANSFORMS)
        return _build(ast.parse(code, mode='eval').body)
    except MathError:
        raise
    except Exception as exc:  # sympy har xil xato turini otadi
        raise _unreadable() from exc


def _pretty(obj) -> str:
    return pretty(obj, use_unicode=True)


def _quadratic_steps(poly: Poly, var) -> list[str]:
    """ax^2+bx+c=0 uchun diskriminant qadamlari — Photomath uslubidagi tushuntirish."""
    a, b, c = (poly.all_coeffs() + [0, 0, 0])[:3]
    d = b * b - 4 * a * c
    steps = [
        f'Kvadrat tenglama: a={a}, b={b}, c={c}',
        f'Diskriminant: D = b² − 4ac = ({b})² − 4·({a})·({c}) = {d}',
    ]
    if d > 0:
        x1 = simplify((-b + sqrt(d)) / (2 * a))
        x2 = simplify((-b - sqrt(d)) / (2 * a))
        steps.append('D > 0 — ikkita ildiz bor:')
        steps.append(f'x₁ = (−b + √D) / 2a = {x1}')
        steps.append(f'x₂ = (−b − √D) / 2a = {x2}')
    elif d == 0:
        x1 = simplify(Rational(-b, 2 * a))
        steps.append(f'D = 0 — bitta ildiz: x = −b / 2a = {x1}')
    else:
        steps.append('D < 0 — haqiqiy ildiz yo‘q (kompleks ildizlar).')
    return steps


def _solve_equation(text: str) -> dict:
    lhs_s, rhs_s = text.split('=', 1)
    lhs, rhs = _parse(lhs_s), _parse(rhs_s)
    expr = simplify(lhs - rhs)
    if _degree(expr) > MAX_SOLVE_DEGREE:
        raise _too_big()
    free = sorted(expr.free_symbols, key=lambda s: s.name)
    if not free:
        ok = simplify(lhs - rhs) == 0
        return {
            'input': text,
            'pretty': _pretty(Eq(lhs, rhs)),
            'result': "To'g'ri tenglik ✓" if ok else "Noto'g'ri tenglik ✗",
            'steps': [],
        }
    steps: list[str] = []
    var = free[0]
    try:
        poly = Poly(expr, var)
        if poly.degree() == 2 and len(free) == 1:
            steps = _quadratic_steps(poly, var)
        elif poly.degree() == 1 and len(free) == 1:
            a, b = (poly.all_coeffs() + [0, 0])[:2]
            steps = [
                f'Chiziqli tenglama: {a}·{var} + ({b}) = 0',
                f'{var} = {simplify(Rational(-1) * b / a) if a else "—"}',
            ]
    except Exception:  # noqa: BLE001 — polinom bo'lmasa qadamlar shart emas
        pass
    roots = solve(Eq(lhs, rhs), var)
    result = ', '.join(f'{var} = {r}' for r in roots) if roots else 'Yechim topilmadi'
    return {'input': text, 'pretty': _pretty(Eq(lhs, rhs)), 'result': result, 'steps': steps}


def _simplify_expression(text: str) -> dict:
    """Tenglik yo'q — soddalashtirish / ko'paytuvchilarga ajratish."""
    expr = _parse(text)
    simplified = simplify(expr)
    factored = factor(expr)
    steps = []
    if simplified != expr:
        steps.append(f'Soddalashtirilgan: {simplified}')
    if factored not in (expr, simplified):
        steps.append(f"Ko'paytuvchilar: {factored}")
    return {
        'input': text,
        'pretty': _pretty(expr),
        'result': str(simplified if simplified != expr else factored),
        'steps': steps,
    }


def solve_math(text: str) -> dict:
    """Kirish: '2x^2 - 5x + 3 = 0' yoki 'x^2 - 9' kabi matn. Chiqish: natija + qadamlar."""
    text = clean_text(text, 'text')
    if not text:
        raise MathError(_('Formula kiriting.'))
    if len(text) > MAX_LEN:
        raise MathError(_('Formula juda uzun.'))
    try:
        return _solve_equation(text) if '=' in text else _simplify_expression(text)
    except MathError:
        raise
    except Exception as exc:  # noqa: BLE001 — SymPy yecha olmaydigan tenglama 500 emas, tushunarli xato bo'lsin
        raise MathError(_("Bu ifodani yechib bo'lmadi.")) from exc
