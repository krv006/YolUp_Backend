"""100 ballik baholash tizimi olib tashlandi: eski `hundred` vazifalar `five` (5 ballik) ga o'tkaziladi,
ularning baholangan topshiriqlari `overall_score` (foiz) dan 5 ballikka qayta hisoblanadi."""
from django.db import migrations


def to_five(apps, schema_editor):
    Assignment = apps.get_model('homework', 'Assignment')
    Submission = apps.get_model('homework', 'Submission')
    hundred = list(Assignment.objects.filter(grading='hundred').values_list('id', flat=True))
    if not hundred:
        return
    for sub in Submission.objects.filter(assignment_id__in=hundred, overall_score__isnull=False).iterator():
        sub.grade_value = round(min(5.0, max(1.0, sub.overall_score / 20)), 1)
        sub.save(update_fields=['grade_value'])
    Assignment.objects.filter(id__in=hundred).update(grading='five', max_score=5)


class Migration(migrations.Migration):
    dependencies = [('homework', '0021_assignment_voice')]
    operations = [migrations.RunPython(to_five, migrations.RunPython.noop)]
