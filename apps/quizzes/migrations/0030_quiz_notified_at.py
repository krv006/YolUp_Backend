"""Test ochilganda yuboriladigan xabar belgisi. Hozirgacha ochilgan guruh testlari "xabar berilgan" deb belgilanadi:
aks holda birinchi ishga tushishda eski testlar haqida ommaviy xabar ketardi."""
from django.db import migrations, models
from django.db.models import Q
from django.utils import timezone


def mark_opened(apps, schema_editor):
    now = timezone.now()
    apps.get_model('quizzes', 'Quiz').objects.filter(course__isnull=False, status='published').filter(
        Q(opens_at__isnull=True) | Q(opens_at__lte=now),
    ).update(notified_at=now)


class Migration(migrations.Migration):
    dependencies = [('quizzes', '0029_quiz_title_trgm')]
    operations = [
        migrations.AddField('quiz', 'notified_at', models.DateTimeField(blank=True, null=True)),
        migrations.RunPython(mark_opened, migrations.RunPython.noop),
    ]
