"""Formula yechuvchi foydalanuvchi matnini kod sifatida bajarmasligi va serverni band qilib qo'ymasligi kerak.

SymPy `parse_expr` matnni `eval` qiladi: tekshiruvsiz o'quvchi serverda istalgan Python buyrug'ini yurgiza olardi."""
import os
import threading

from django.test import SimpleTestCase

from apps.board.math_solver import MathError, solve_math

MARKER = 'YOLUP_SOLVER_MARKER'


def outcome(expr: str, seconds: float = 10.0):
    """`solve_math` ni alohida oqimda yuritadi: natija, xato yoki `'timeout'` (test to'plami osilib qolmasin)."""
    box = []

    def run():
        try:
            box.append(solve_math(expr))
        except BaseException as exc:  # noqa: BLE001 — xato turi tekshiriladi
            box.append(exc)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(seconds)
    return box[0] if box else 'timeout'


class CodeExecutionTests(SimpleTestCase):
    def test_python_code_is_rejected_and_never_runs(self):
        os.environ.pop(MARKER, None)
        payloads = [
            f"__import__('os').environ.__setitem__('{MARKER}', '1')",
            "__import__('os').getpid()",
            "().__class__.__bases__[0].__subclasses__()",
            "x.__class__",
            "(1).numerator",
            "[1, 2]",
            "lambda: 1",
            "1 if x else 2",
            "x for x in y",
            "a = __import__('os')",
        ]
        for expr in payloads:
            with self.subTest(expr=expr):
                self.assertIsInstance(outcome(expr), MathError)
        self.assertNotIn(MARKER, os.environ)

    def test_builtin_names_are_only_letters(self):
        """`open`, `eval`, `globals` kabi nomlar Python funksiyasi emas, oddiy belgi: hech narsa bajarmaydi."""
        for expr in ('globals()', 'open(1)', 'eval(1)', 'exit()', 'quit()', 'help()', 'vars()', 'dir()'):
            with self.subTest(expr=expr):
                result = outcome(expr)
                if not isinstance(result, MathError):
                    self.assertNotIn('__', result['result'])
                    self.assertNotIn('built-in', result['result'])


class ResourceLimitTests(SimpleTestCase):
    def test_huge_computations_are_rejected_quickly(self):
        for expr in (
            '9**9**9**9', '2^1000000000', '9^9^9', '(10^50)^100', 'factorial(100000000)', '100000000!',
            'binomial(10^9, 10^8)', '(x+1)^100000', 'x^100000 - 1 = 0', '((x+1)^100)^100', 'root(10^50, 10^-9)',
            '2^(1/10^-9)', 'factorial(factorial(10))', 'diff(x^2, x, 100000000)', '1' + '0' * 200,
        ):
            with self.subTest(expr=expr[:40]):
                self.assertIsInstance(outcome(expr), MathError)


    def test_inputs_that_would_keep_a_worker_busy_are_rejected(self):
        for expr in ('x^100 - x - 1 = 0', 'x^50 + x^3 + 7 = 0', '(x+y)^60 = 1', 'integrate(1/(x^100+1), x)',
                     'expand((x+y+z)^60)', 'integrate(sin(x)^100, x)'):
            with self.subTest(expr=expr):
                self.assertIsInstance(outcome(expr), MathError)


class UnsolvableTests(SimpleTestCase):
    def test_sympy_failures_are_readable_errors_not_server_errors(self):
        for expr in ('x - cos(x) = 0', 'Abs(x-1) = 2', 'sum = 4', 'S = a*b', 'solve(x-1)', 'E = m*c^2', 'x > 1'):
            with self.subTest(expr=expr):
                result = outcome(expr)
                self.assertTrue(isinstance(result, (dict, MathError)), repr(result))


class SchoolMathStillWorksTests(SimpleTestCase):
    def test_answers_do_not_change(self):
        expected = {
            'x^2 - 9 = 0': 'x = -3, x = 3',
            '2x^2 - 5x + 3 = 0': 'x = 1, x = 3/2',
            'x^2-9': '(x - 3)*(x + 3)',
            'sin(x)^2+cos(x)^2': '1',
            'diff(x^2, x)': '2*x',
            'integrate(x^2, x)': 'x**3/3',
            'sqrt(16)+5!': '124',
            '2xy + 3yx': '5*x*y',
            'pi*2': '2*pi',
            'log(100, 10)': '2',
            'ln(E^2)': '2',
            'abs(-5)': '5',
            'gcd(12, 18)': '6',
            'lcm(4, 6)': '12',
            'binomial(5,2)': '10',
            '3 = 3': "To'g'ri tenglik ✓",
            '2 = 5': "Noto'g'ri tenglik ✗",
            'x + 1 = 3': 'x = 2',
            'a^2 - b^2': '(a - b)*(a + b)',
            'sqrt(x) = 3': 'x = 9',
            'x^3 - 6x^2 + 11x - 6 = 0': 'x = 1, x = 2, x = 3',
            '2^x = 8': 'x = 3',
            'cos(pi/3)': '1/2',
            '1/2 + 1/3': '5/6',
            'limit(sin(x)/x, x, 0)': '1',
            'floor(3.7)': '3',
            '5 % 3': '2',
            '10^6 + 1': '1000001',
            '123456789*987654321': '121932631112635269',
            'root(27, 3)': '3',
            'cbrt(8)': '2',
            'y = 2x + 1': 'x = y/2 - 1/2',
            'a = b': 'a = b',
        }
        for expr, answer in expected.items():
            with self.subTest(expr=expr):
                result = outcome(expr)
                self.assertIsInstance(result, dict, repr(result))
                self.assertEqual(result['result'], answer)
