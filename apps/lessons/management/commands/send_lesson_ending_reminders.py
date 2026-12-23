"""Tugashiga oz qolgan jonli dars o'qituvchisidan davom ettirishni so'rash (har daqiqada, `run_scheduler`).

    python manage.py send_lesson_ending_reminders
"""
from django.core.management.base import BaseCommand

from apps.lessons import services


class Command(BaseCommand):
    help = "Tugashiga 10 daqiqa qolgan jonli darslar o'qituvchilariga uzaytirish so'rovini yuboradi."

    def handle(self, *args, **options):
        sent = services.send_lesson_ending_reminders()
        self.stdout.write(self.style.SUCCESS(f"Yuborilgan so'rovlar: {sent}"))
