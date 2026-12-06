"""Global qidiruv (`icontains` = `UPPER(col) LIKE UPPER(%q%)`) uchun trigram GIN indeksi — faqat PostgreSQL (2026-12-06 audit)."""
from django.db import migrations


def forwards(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    schema_editor.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
    schema_editor.execute('CREATE INDEX IF NOT EXISTS chat_message_text_trgm ON chat_message USING gin (UPPER("text") gin_trgm_ops)')


def backwards(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('DROP INDEX IF EXISTS chat_message_text_trgm')


class Migration(migrations.Migration):
    dependencies = [('chat', '0015_chat_files_random_names')]
    operations = [migrations.RunPython(forwards, backwards)]
