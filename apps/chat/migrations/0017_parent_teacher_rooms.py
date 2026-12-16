"""Avval tasdiqlangan bog'lanishlar uchun ota-ona ↔ farzand o'qituvchisi 1:1 xonalari."""
from django.db import migrations


def forwards(apps, schema_editor):
    Link = apps.get_model('accounts', 'ParentChildLink')
    Enrollment = apps.get_model('lessons', 'Enrollment')
    ChatRoom = apps.get_model('chat', 'ChatRoom')
    for parent_id, student_id in Link.objects.filter(status='approved').values_list('parent_id', 'student_id').iterator():
        teachers = set(Enrollment.objects.filter(
            student_id=student_id, status='approved', course__teacher__is_active=True,
        ).values_list('course__teacher_id', flat=True))
        for teacher_id in teachers:
            ChatRoom.objects.get_or_create(
                kind='direct', teacher_id=teacher_id, student_id=parent_id, defaults={'direct_status': 'active'},
            )


class Migration(migrations.Migration):
    dependencies = [('chat', '0016_message_text_trgm'), ('accounts', '0001_initial'), ('lessons', '0001_initial')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
