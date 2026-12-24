"""Jonli va ovozli xonadan haqqi yo'qlarni chiqaradi (`apps/live/room_guard.py`).

    python manage.py enforce_room_access

Sabab: LiveKit tokeni o'zi bekor bo'lmaydi, ilova esa uni keshda saqlaydi.
"""
from django.core.management.base import BaseCommand

from apps.live import room_guard


class Command(BaseCommand):
    help = "Chetlashtirilgan yoki guruhdan chiqarilgan foydalanuvchilarni jonli xonalardan chiqaradi."

    def handle(self, *args, **options):
        count = room_guard.remove_uninvited()
        self.stdout.write(self.style.SUCCESS(f'Chiqarilgan/yopilgan: {count}'))
