"""Ochilish vaqti (`opens_at`) kelgan testlar haqida guruhga bir martalik xabar. `run_scheduler` har daqiqada chaqiradi."""
from django.core.management.base import BaseCommand

from apps.quizzes import services


class Command(BaseCommand):
    help = "Ochilish vaqti kelgan, hali xabar berilmagan testlar haqida o'quvchilarga bildirishnoma yuboradi."

    def handle(self, *args, **options):
        self.stdout.write(f'Xabar berildi: {services.notify_opened_quizzes()} ta test')
