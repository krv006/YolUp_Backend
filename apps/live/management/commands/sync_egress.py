"""Server tomonda dars yozuvi (LiveKit Egress) — davriy qadam.

    python manage.py sync_egress

Jonli darslarda yozuv boshlanmagan bo'lsa boshlaydi (o'qituvchi qayta kirib xona qayta ochilganda ham), tugagan darslarning
Egress qismlarini bitta faylga ulab, yozuvni tayyor qiladi va guruhga e'lon qiladi. `RECORDING_EGRESS=0` yoki fayllar bu
serverda bo'lmasa (`RECORDINGS_LOCAL=0`) hech narsa qilmaydi. Batafsil: `apps/live/egress.py`.
"""
from django.core.management.base import BaseCommand

from apps.live import egress


class Command(BaseCommand):
    help = "Dars yozuvini server tomonda (LiveKit Egress) boshlaydi va yakunlaydi."

    def handle(self, *args, **options):
        report = egress.sync()
        if any(report.values()):
            self.stdout.write(f"Egress: boshlandi {report['started']}, to'xtatildi {report['stopped']}, yakunlandi {report['finalized']}")
