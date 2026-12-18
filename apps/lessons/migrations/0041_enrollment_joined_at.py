from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('lessons', '0040_lesson_first_live_at')]

    operations = [
        migrations.AddField(
            model_name='enrollment', name='joined_at', field=models.DateTimeField(blank=True, null=True),
        ),
    ]
