"""Hamma login kichik harfga o'tadi (`Kamron` -> `kamron`). Kirish harf kattaligiga qaramaydi, shuning uchun hech kim tashqarida qolmaydi.

Faqat harfi bilan farq qiladigan loginlar (`Kamron` va `kamron`) — ikki xil odam: ularga tegilmaydi (aks holda biriniki yo'qolardi),
ro'yxati ekranga chiqadi — admin bittasiga boshqa login beradi.
"""
from collections import defaultdict

from django.db import migrations


def lowercase(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    groups = defaultdict(list)
    for pk, username in User._base_manager.values_list('pk', 'username'):
        groups[username.lower()].append((pk, username))
    for lowered, rows in groups.items():
        if len(rows) > 1:
            print('  Harfi bilan farq qiladigan loginlar, ozgartirilmadi:', ', '.join(ascii(name) for _pk, name in rows))
        elif rows[0][1] != lowered:
            User._base_manager.filter(pk=rows[0][0]).update(username=lowered)


class Migration(migrations.Migration):
    dependencies = [('accounts', '0028_email_ever_verified')]
    operations = [
        migrations.AlterModelManagers(name='user', managers=[]),
        migrations.RunPython(lowercase, migrations.RunPython.noop),
    ]
