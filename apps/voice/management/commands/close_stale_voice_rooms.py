"""Haqiqatda bo'shab qolgan, lekin DB'da "live" bo'lib qolgan ovozli xonalarni yopadi.

    python manage.py close_stale_voice_rooms

Odatda xona o'zi yopiladi — oxirgi ishtirokchi `leave/` chaqirganda
(`apps.voice.services._maybe_close_if_empty`). Bu buyruq faqat xavfsizlik
to'ri: tarmoq uzilib `leave/` hech qachon chaqirilmagan hollar uchun (brauzer
qulab tushishi va h.k.) — LiveKit'ning HAQIQIY xona holatini tekshirib,
DB bilan mos kelmasa tuzatadi. `auto_finish_expired_lessons` bilan bir xil
kadrda (5 daqiqa) cron orqali ishga tushirilishi kifoya.
"""
import asyncio
import logging
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from livekit.api import LiveKitAPI, ServerError, ServerErrorCode
from livekit.protocol.room import ListParticipantsRequest

from apps.voice.models import VoiceRoom, VoiceRoomParticipant
from apps.voice.services import livekit_http_url

logger = logging.getLogger('apps')

# Hozirgina ochilgan (yoki hozirgina kirilgan) xonada LiveKit ulanishi hali o'rnatilmagan bo'lishi mumkin: "bo'sh" deb yopilmasin
GRACE = timedelta(minutes=2)
# Rejalashtirilgan, lekin hech kim boshlamagan xona guruhda yangi xona ochishni to'sib turmasin
UNSTARTED_LIMIT = timedelta(hours=24)


def _is_confirmed_empty(room: VoiceRoom) -> bool:
    """Faqat LiveKit aniq javob berganda True: ishtirokchi yo'q yoki xona topilmadi.

    Boshqa har qanday xato (tarmoq, kalit, LiveKit o'chiq) holatni noma'lum
    qoldiradi — bunday xonani yopsak, bitta nosozlik hamma jonli xonani yopadi.
    """
    async def _check():
        client = LiveKitAPI(
            url=livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET,
        )
        try:
            result = await client.room.list_participants(ListParticipantsRequest(room=room.room_name))
            return len(result.participants) == 0
        finally:
            await client.aclose()

    try:
        return asyncio.run(_check())
    except ServerError as exc:
        if exc.code == ServerErrorCode.NOT_FOUND:
            return True
        logger.warning("close_stale_voice_rooms: %s tekshirilmadi, xona ochiq qoldi: %s", room.room_name, exc)
    except Exception:  # noqa: BLE001 — bitta xonadagi nosozlik qolganlarini to'xtatmasin
        logger.warning(
            "close_stale_voice_rooms: %s tekshirilmadi, xona ochiq qoldi", room.room_name, exc_info=True,
        )
    return False


class Command(BaseCommand):
    help = "Haqiqatda bo'shab qolgan, lekin DB'da 'live' bo'lib qolgan ovozli xonalarni yopadi."

    def handle(self, *args, **options):
        now = timezone.now()
        closed = VoiceRoom.objects.filter(
            status=VoiceRoom.Status.SCHEDULED, scheduled_at__lt=now - UNSTARTED_LIMIT,
        ).update(status=VoiceRoom.Status.ENDED, ended_at=now)
        fresh = VoiceRoomParticipant.objects.filter(left_at__isnull=True, created_at__gt=now - GRACE).values('room_id')
        for room in VoiceRoom.objects.filter(status=VoiceRoom.Status.LIVE).exclude(started_at__gt=now - GRACE).exclude(pk__in=fresh):
            if not _is_confirmed_empty(room):
                continue
            updated = VoiceRoom.objects.filter(pk=room.pk, status=VoiceRoom.Status.LIVE).update(
                status=VoiceRoom.Status.ENDED, ended_at=timezone.now(),
            )
            if updated:
                VoiceRoomParticipant.objects.filter(room_id=room.pk, left_at__isnull=True).update(
                    left_at=timezone.now(),
                )
                closed += 1
        self.stdout.write(self.style.SUCCESS(f"Yopilgan bo'sh xonalar: {closed}"))
