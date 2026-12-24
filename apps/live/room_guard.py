"""Eshikdagi ikkinchi tekshiruv: LiveKit tokeni o'zi bekor bo'lmaydi.

Ilova tokenni keshda saqlaydi (mobil — 90 daqiqa), token esa 8 soatgacha amal qiladi: chetlashtirilgan yoki guruhdan
chiqarilgan o'quvchi serverdan hech narsa so'ramay xonaga qayta kira oladi. Shu yerda xonadagilar bazadagi ruxsatga
solishtiriladi va ortiqchasi chiqariladi. Tugagan darsning qayta ochilgan xonasini `close_finished_lesson_rooms` yopadi.
"""
import asyncio
import logging
import uuid

import aiohttp
from django.conf import settings
from livekit.api import LiveKitAPI, ServerError, ServerErrorCode
from livekit.protocol.room import (
    DeleteRoomRequest,
    ListParticipantsRequest,
    ListRoomsRequest,
    RoomParticipantIdentity,
)

from apps.accounts.models import User
from apps.core import audit
from apps.lessons.models import Enrollment, Lesson, LessonBan
from apps.voice import services as voice_services
from apps.voice.models import VoiceRoom

from .services import _livekit_http_url

logger = logging.getLogger('apps')
# Javob bermayotgan media server rejalashtiruvchi oqimini daqiqalab ushlab turmasin (aiohttp standarti 5 daqiqa)
LIVEKIT_TIMEOUT_SECONDS = 10


def _call(work):
    async def _run():
        client = LiveKitAPI(
            url=_livekit_http_url(), api_key=settings.LIVEKIT_API_KEY, api_secret=settings.LIVEKIT_API_SECRET,
            timeout=aiohttp.ClientTimeout(total=LIVEKIT_TIMEOUT_SECONDS),
        )
        try:
            return await work(client.room)
        finally:
            await client.aclose()

    return asyncio.run(_run())


async def _occupants(service) -> dict:
    """{xona nomi: [identity, ...]} — faqat dars va ovozli xonalar, ichida odam borlari."""
    found = {}
    for room in (await service.list_rooms(ListRoomsRequest())).rooms:
        if room.num_participants and room.name.startswith(('lesson-', 'voice-')):
            result = await service.list_participants(ListParticipantsRequest(room=room.name))
            found[room.name] = {
                p.identity: bool(getattr(getattr(p, 'permission', None), 'can_publish', False)) for p in result.participants}
    return found


def _user_ids(identities) -> dict:
    """{user_id: identity}. Bizning tokenimizda identity `user-<uuid>`; qolganlari (Egress yozuvchisi) tegilmaydi."""
    found = {}
    for identity in identities:
        prefix, _sep, raw = identity.partition('-')
        if prefix != 'user':
            continue
        try:
            found[uuid.UUID(raw)] = identity
        except ValueError:
            continue
    return found


def _lesson_intruders(lesson: Lesson, present: dict) -> list:
    """Darsga token olish qoidasining o'zi (`services.issue_room_token`): o'qituvchi yoki chetlashtirilmagan a'zo."""
    members = set(
        Enrollment.objects.filter(course_id=lesson.course_id, status=Enrollment.Status.APPROVED, student_id__in=present)
        .values_list('student_id', flat=True)
    )
    members -= set(LessonBan.objects.filter(lesson=lesson, student_id__in=present).values_list('student_id', flat=True))
    members.add(lesson.course.teacher_id)
    members &= set(User.objects.filter(pk__in=present, is_active=True).values_list('pk', flat=True))
    return [user_id for user_id in present if user_id not in members]


def _voice_intruders(room: VoiceRoom, present: dict) -> list:
    users = User.objects.in_bulk(present)
    return [
        user_id for user_id in present
        if user_id not in users or not users[user_id].is_active or not voice_services.may_stay(room, users[user_id])
    ]


def _voice_room(name: str):
    try:
        room_id = uuid.UUID(name.removeprefix('voice-'))
    except ValueError:
        return None
    return VoiceRoom.objects.select_related('course').filter(pk=room_id).first()


def _voice_unpermitted(room: VoiceRoom, present: dict, occupants: dict) -> list:
    """Gapirishga haqqi yo'q, lekin LiveKit'da mikrofoni ochiq (tartib almashgunga qadar olingan token bilan kirgan)."""
    if room.speak_mode != VoiceRoom.SpeakMode.RAISE_HAND:
        return []
    publishing = [user_id for user_id, identity in present.items() if occupants.get(identity)]
    users = User.objects.in_bulk(publishing)
    return [user_id for user_id in publishing if user_id in users and not voice_services.may_speak(room, users[user_id])]


def _plan(occupants: dict) -> tuple[list, list, list]:
    """Bazaga qarab nima qilinadi: (chiqariladiganlar [(xona, identity, obyekt, user_id)], yopiladiganlar [xona],
    mikrofoni yopiladiganlar [(xona, identity)])."""
    evict, close, mute = [], [], []
    lessons = {
        lesson.room_name: lesson for lesson in Lesson.objects.select_related('course').filter(
            room_name__in=[n for n in occupants if n.startswith('lesson-')], status=Lesson.Status.LIVE)
    }
    for name, identities in occupants.items():
        present = _user_ids(identities)
        if name in lessons:
            target, intruders = lessons[name], _lesson_intruders(lessons[name], present)
        elif name.startswith('voice-') and (target := _voice_room(name)) is not None:
            if target.status != VoiceRoom.Status.LIVE:  # yopilgan xona eski token bilan qayta ochilgan
                close.append(name)
                continue
            intruders = _voice_intruders(target, present)
            staying = {user_id: identity for user_id, identity in present.items() if user_id not in intruders}
            mute += [(name, staying[user_id]) for user_id in _voice_unpermitted(target, staying, identities)]
        else:
            continue
        evict += [(name, present[user_id], target, user_id) for user_id in intruders]
    return evict, close, mute


async def _apply(service, evict: list, close: list, mute: list) -> tuple[list, list, list]:
    removed, closed, muted = [], [], []
    for name, identity in mute:
        try:
            await service.update_participant(voice_services.speaking_update(name, identity, False))
        except ServerError as exc:
            if exc.code != ServerErrorCode.NOT_FOUND:
                logger.warning('mikrofonni yopib bo\'lmadi (%s)', name, exc_info=True)
            continue
        muted.append((name, identity))
    for item in evict:
        try:
            await service.remove_participant(RoomParticipantIdentity(room=item[0], identity=item[1]))
        except ServerError as exc:
            if exc.code != ServerErrorCode.NOT_FOUND:
                logger.warning('xonadan chiqarib bo\'lmadi (%s)', item[0], exc_info=True)
            continue
        removed.append(item)
    for name in close:
        try:
            await service.delete_room(DeleteRoomRequest(room=name))
        except ServerError as exc:
            if exc.code != ServerErrorCode.NOT_FOUND:
                logger.warning('xonani yopib bo\'lmadi (%s)', name, exc_info=True)
            continue
        closed.append(name)
    return removed, closed, muted


def remove_uninvited() -> int:
    """Haqqi yo'qlarni xonadan chiqaradi. Qaytaradi: chiqarilganlar + yopilgan xonalar + yopilgan mikrofonlar soni."""
    try:
        occupants = _call(_occupants)
        evict, close, mute = _plan(occupants) if occupants else ([], [], [])
        if not (evict or close or mute):
            return 0
        removed, closed, muted = _call(lambda service: _apply(service, evict, close, mute))
    except (OSError, aiohttp.ClientError, asyncio.TimeoutError, ServerError) as exc:
        logger.info('room_guard: LiveKit javob bermadi: %s', exc)
        return 0
    for name, _identity, target, user_id in removed:
        logger.warning("Ruxsatsiz ishtirokchi xonadan chiqarildi (%s, foydalanuvchi %s)", name, user_id)
        audit.record(action='room.evict', target=target, meta={'user_id': str(user_id)})
    for name in closed:
        logger.warning("Yopilgan ovozli xona qayta ochilgan edi, yopildi: %s", name)
    for name, identity in muted:
        logger.info("Ruxsatsiz ochiq mikrofon yopildi (%s, %s)", name, identity)
    return len(removed) + len(closed) + len(muted)
