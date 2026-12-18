from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('lessons', '0039_lesson_title_trgm')]

    operations = [
        migrations.AddField(
            model_name='lesson', name='first_live_at', field=models.DateTimeField(blank=True, null=True),
        ),
    ]
