"""E'lon rejimi olib tashlandi: yoqilgan guruhlarda o'quvchilar yana yoza olsin."""
from django.db import migrations


def open_rooms(apps, schema_editor):
    apps.get_model('chat', 'ChatRoom').objects.filter(announcement_only=True).update(announcement_only=False)


class Migration(migrations.Migration):
    dependencies = [('chat', '0017_parent_teacher_rooms')]
    operations = [migrations.RunPython(open_rooms, migrations.RunPython.noop)]
