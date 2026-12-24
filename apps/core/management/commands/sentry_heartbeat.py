"""Rejalashtiruvchi tirikligini Sentry Crons'ga bildiradi: belgi kelmay qolsa Sentry ogohlantiradi.
Sentry yoqilmagan bo'lsa (`SENTRY_DSN` bo'sh) hech narsa qilmaydi."""
from django.core.management.base import BaseCommand
from sentry_sdk.crons import capture_checkin

MONITOR = 'yolup-scheduler'
SCHEDULE = {
    'schedule': {'type': 'interval', 'value': 5, 'unit': 'minute'},
    'checkin_margin': 5,
    'max_runtime': 5,
}


class Command(BaseCommand):
    help = 'Rejalashtiruvchi tirik ekanini Sentry\'ga bildiradi.'

    def handle(self, *args, **options):
        capture_checkin(monitor_slug=MONITOR, status='ok', monitor_config=SCHEDULE)
