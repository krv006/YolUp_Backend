"""Toza baza uchun boshlang'ich hisoblar (faqat foydalanuvchilar, boshqa ma'lumot yo'q).

    python manage.py seed_users

Parol hammasiga: 1.
  O'qituvchilar: Kamron, Husunboy, Abdumomin, Shahriyor, Muhammaddiyor, Jaloliddin, teacher1
  O'quvchilar:   student1, student2, student3
  Ota-onalar:    parent1, parent2, parent3

Ota-ona va o'quvchi bir-biriga BOG'LANMAYDI (bog'lashni qo'lda qilasiz). Qayta ishga tushirish xavfsiz: bor hisobning
roli va paroli qayta o'rnatiladi, boshqa ma'lumoti (kurslari, xabarlari) tegilmaydi.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User

PASSWORD = '1'
TEACHERS = ['Kamron', 'Husunboy', 'Abdumomin', 'Shahriyor', 'Muhammaddiyor', 'Jaloliddin', 'teacher1']
STUDENTS = ['student1', 'student2', 'student3']
PARENTS = ['parent1', 'parent2', 'parent3']


def accounts():
    for names, role in ((TEACHERS, User.Role.TEACHER), (STUDENTS, User.Role.STUDENT), (PARENTS, User.Role.PARENT)):
        for username in names:
            yield username, role


class Command(BaseCommand):
    help = "Boshlang'ich hisoblar: 7 o'qituvchi, 3 o'quvchi, 3 ota-ona (parol: 1, bog'lanmagan)."

    @transaction.atomic
    def handle(self, *args, **options):
        for username, role in accounts():
            user = User.objects.filter(username__iexact=username).first()
            created = user is None
            if created:
                user = User(username=username)
            user.role = role
            user.is_active = True
            user.is_approved = True
            if not user.first_name:
                user.first_name = username[:1].upper() + username[1:]
            user.set_password(PASSWORD)  # to'g'ridan-to'g'ri — parol validatsiyasi API'da
            user.save()
            self.stdout.write(f"  {'+' if created else '~'} {user.username:<15} {user.get_role_display()}")
        self.stdout.write(self.style.SUCCESS(f"Tayyor: {len(TEACHERS)} o'qituvchi, {len(STUDENTS)} o'quvchi, "
                                             f"{len(PARENTS)} ota-ona. Parol: {PASSWORD}"))
