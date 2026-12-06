"""Global qidiruv (`icontains` = `UPPER(col) LIKE UPPER(%q%)`) uchun trigram GIN indeksi — faqat PostgreSQL (2026-12-06 audit)."""
from django.db import migrations


def forwards(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    schema_editor.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
    schema_editor.execute('CREATE INDEX IF NOT EXISTS quizzes_quiz_title_trgm ON quizzes_quiz USING gin (UPPER("title") gin_trgm_ops)')


def backwards(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('DROP INDEX IF EXISTS quizzes_quiz_title_trgm')


class Migration(migrations.Migration):
    dependencies = [('quizzes', '0028_ai_usage')]
    operations = [migrations.RunPython(forwards, backwards)]
