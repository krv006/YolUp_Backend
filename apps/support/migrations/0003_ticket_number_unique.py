from django.db import migrations, models


class Migration(migrations.Migration):
    """Murojaat raqami (#1042): 0002 mavjud qatorlarni to'ldirdi — endi majburiy va noyob."""

    dependencies = [
        ('support', '0002_help_center_v2'),
    ]

    operations = [
        migrations.AlterField(
            model_name='supportticket',
            name='number',
            field=models.PositiveIntegerField(help_text="Ekranda ko'rinadigan raqam (#1042)", unique=True),
        ),
    ]
