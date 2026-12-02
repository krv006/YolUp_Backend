from django.core.management.base import BaseCommand

from apps.adminpanel import services


class Command(BaseCommand):
    help = "Tariflar bo'yicha bugungi ko'rsatkichlarni (o'qituvchilar, MRR, o'quvchilar, soatlar) yozadi — 'o'tgan oyga nisbatan' farqlar uchun."

    def handle(self, *args, **options):
        snap = services.take_snapshot()
        self.stdout.write(f'{snap.date}: o\'qituvchilar {snap.teachers_total}, MRR ${snap.mrr}, o\'quvchilar {snap.students}, soat {snap.hours_total}')
