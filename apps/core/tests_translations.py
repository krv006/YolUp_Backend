"""Foydalanuvchiga ko'rinadigan har bir matn ruscha va inglizcha tarjimaga ega bo'lsin (`locale/{ru,en}`)."""
import ast
import re

from django.conf import settings
from django.test import SimpleTestCase

FUNCTIONS = {'_', 'gettext', 'gettext_lazy'}
STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
PLACEHOLDER = re.compile(r'%\(\w+\)[.\d]*[sdf]|\{\w+\}')


def source_texts() -> dict:
    """{matn: birinchi uchragan joyi} — `apps/` va `root/` dagi `_("...")` chaqiruvlaridan (testlar va migratsiyalarsiz)."""
    found = {}
    for folder in ('apps', 'root'):
        for path in sorted((settings.BASE_DIR / folder).rglob('*.py')):
            if path.name.startswith('tests') or 'migrations' in path.parts:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.Call) and getattr(node.func, 'id', '') in FUNCTIONS and node.args:
                    text = node.args[0]
                    if isinstance(text, ast.Constant) and isinstance(text.value, str) and text.value:
                        found.setdefault(text.value, f'{path.relative_to(settings.BASE_DIR)}:{node.lineno}')
    return found


def translations(language: str) -> dict:
    """`.po` dagi {msgid: msgstr}; `fuzzy` yozuvlar hisobga olinmaydi (Django ham ularni ishlatmaydi)."""
    result = {}
    text = (settings.BASE_DIR / 'locale' / language / 'LC_MESSAGES' / 'django.po').read_text(encoding='utf-8')
    for block in re.split(r'\n\s*\n', text):
        lines = [line for line in block.splitlines() if not line.startswith('#~')]
        if any(line.startswith('#,') and 'fuzzy' in line for line in lines):
            continue
        parts, field = {'msgid': '', 'msgstr': ''}, None
        for line in lines:
            if line.startswith(('msgid ', 'msgstr ')):
                field = line.split(' ', 1)[0]
            if field and not line.startswith('#'):
                parts[field] += ''.join(ast.literal_eval(f'"{piece}"') for piece in STRING.findall(line))
        result[parts['msgid']] = parts['msgstr']
    return result


class TranslationTests(SimpleTestCase):
    def test_every_text_is_translated(self):
        texts = source_texts()
        self.assertGreater(len(texts), 500)  # qidiruvning o'zi ishlayotganiga ishonch
        for language in ('ru', 'en'):
            catalog = translations(language)
            missing = [f'{place}: {text}' for text, place in texts.items() if not catalog.get(text)]
            self.assertEqual(missing, [], f"locale/{language} da tarjimasi yo'q matnlar")

    def test_translations_keep_the_placeholders(self):
        for language in ('ru', 'en'):
            broken = [text for text, translated in translations(language).items() if text and translated
                      and sorted(PLACEHOLDER.findall(text)) != sorted(PLACEHOLDER.findall(translated))]
            self.assertEqual(broken, [], f'locale/{language}')
