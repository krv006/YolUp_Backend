"""Dars yozuvini boshqarish: o'qituvchi tanlaydi, server yozadi (2026-12-28).

iPhone, Android, Mac va Windows uchun bitta qoida: qurilma hech narsa yozmaydi, faqat tanlovni yuboradi.
  - o'qituvchi darsga kirganda mijoz `POST /live/token/ {recording_prompt: true}` yuboradi: tanlov qilinmaguncha yozuv
    boshlanmaydi. Bu maydonni yubormaydigan eski mijozlarda yozuv avvalgidek o'zi boshlanadi;
  - `PATCH /lessons/<id>/recording-control/ {enabled}` — kirishdagi oynadan ham, dars sozlamalaridan ham shu chaqiriladi.
    Dars davomida istalgancha to'xtatib, qayta boshlash mumkin: qismlar dars tugagach bitta yozuv bo'ladi.
Yozishning o'zi: `egress.py`."""
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core import audit, background
from apps.lessons.models import Lesson, LessonRecording

from . import egress

Mode = Lesson.RecordMode


def is_active(lesson: Lesson) -> bool:
    from apps.lessons.selectors import recording_running_q

    return lesson.status == Lesson.Status.LIVE and LessonRecording.objects.filter(recording_running_q(), lesson=lesson).exists()


def state(lesson: Lesson) -> dict:
    """`enabled` — tanlov (`null`: hali tanlanmagan), `active` — yozuv haqiqatan ketyapti, `server_recording` — server yoza
    oladi (`false` bo'lsa yozuvni avvalgidek qurilma bo'laklab yuboradi)."""
    enabled = {Mode.ON: True, Mode.OFF: False}.get(lesson.record_mode)
    return {
        'enabled': enabled, 'decided': enabled is not None, 'active': is_active(lesson), 'server_recording': egress.enabled(),
    }


def broadcast(lesson: Lesson) -> None:
    """Darsdagi hamma qurilmaga: REC belgisi va o'qituvchining boshqa qurilmasidagi tugma."""
    from .services import _broadcast

    current = state(lesson)
    _broadcast(lesson.id, 'broadcast_recording_state', current['enabled'], current['active'])


def _check_teacher(user, lesson: Lesson) -> None:
    if lesson.course.teacher_id != user.id:
        raise PermissionDenied(_("Dars yozuvini faqat dars o'qituvchisi boshqaradi."))


def info(*, user, lesson: Lesson) -> dict:
    _check_teacher(user, lesson)
    return state(lesson)


def ask(lesson: Lesson) -> None:
    """Mijoz o'qituvchidan so'raydi: javobgacha yozilmaydi. Tanlov qilingan bo'lsa o'zgarmaydi; eski mijozda boshlangan
    yozuv ketayotgan bo'lsa to'xtatilmaydi."""
    if lesson.record_mode:
        return
    mode = Mode.ON if is_active(lesson) else Mode.ASK
    Lesson.objects.filter(pk=lesson.pk, record_mode='').update(record_mode=mode)
    lesson.refresh_from_db(fields=['record_mode'])


@transaction.atomic
def choose(*, teacher, lesson: Lesson, enabled, request=None) -> dict:
    """"Yozilsin" / "Yozilmasin" (kirishdagi oyna yoki dars sozlamalari)."""
    _check_teacher(teacher, lesson)
    if not isinstance(enabled, bool):
        raise ValidationError({'enabled': _("true yoki false bo'lishi kerak.")})
    # Qulf: ikki qurilmadan yoki dars yakuni bilan bir vaqtda kelgan so'rovlar navbat bilan
    lesson = Lesson.objects.select_for_update(of=('self',), no_key=True).select_related('course').get(pk=lesson.pk)
    if lesson.status in (Lesson.Status.FINISHED, Lesson.Status.CANCELLED):
        raise ValidationError(_('Dars tugagan yoki bekor qilingan.'))
    mode = Mode.ON if enabled else Mode.OFF
    changed = lesson.record_mode != mode
    if changed:
        lesson.record_mode = mode
        lesson.save(update_fields=['record_mode', 'updated_at'])
        audit.record(action='recording.control', actor=teacher, target=lesson, meta={'enabled': enabled}, request=request)
        transaction.on_commit(lambda: broadcast(lesson), robust=True)
    # Takroriy bosishda ham: birinchi urinishda LiveKit javob bermagan bo'lishi mumkin (ikkinchi yozuv ochilmaydi)
    if egress.enabled() and lesson.status == Lesson.Status.LIVE:
        job = egress.start_now if enabled else egress.apply_off
        transaction.on_commit(lambda: background.run(job, lesson.id), robust=True)
    return state(lesson)
