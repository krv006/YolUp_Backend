from django.db import migrations

SEED = [
    # key, nomi, narx (USD/oy), sinov kunlari, max o'quvchi, max guruh, guruhdagi o'quvchi
    ('start', 'Start', 15, None, 70, 3, 30),
    ('pro', 'Pro', 30, None, 150, 7, 45),
    ('business', 'Business', 50, None, None, None, 45),
    ('demo', 'Demo (bepul sinov)', 0, 7, 15, 1, 15),
]


def seed(apps, schema_editor):
    Plan = apps.get_model('adminpanel', 'Plan')
    for key, name, price, trial, students, groups, size in SEED:
        Plan.objects.get_or_create(key=key, defaults={
            'name': name, 'price_monthly': price, 'trial_days': trial, 'max_students': students, 'max_groups': groups, 'group_size': size,
        })


class Migration(migrations.Migration):
    dependencies = [('adminpanel', '0001_initial')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
