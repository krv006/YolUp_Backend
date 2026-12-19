"""O'qituvchi jonli darsda o'quvchi ekranini so'raydi (2026-12-20): ko'rish yoki ko'rish + masofadan boshqarish.

Hech narsa o'quvchi roziligisiz ochilmaydi va boshqarishga alohida rozilik beriladi. Server faqat so'rov/rozilik/to'xtatish holatini
va ekran ulashish ruxsatini yuritadi: ekran tasviri LiveKit treki, sichqoncha/klaviatura buyruqlari esa LiveKit data kanali orqali
to'g'ridan-to'g'ri o'quvchi ilovasiga boradi (buyruqni kompyuterda faqat o'rnatilgan desktop ilova bajara oladi, brauzer emas)."""
import asyncio
import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.models import User
from apps.core import audit
from apps.lessons.models import Enrollment, Lesson, LessonBan, ScreenAccess

from . import services

REQUEST_TTL = timedelta(seconds=60)  # shu vaqtda javob berilmasa so'rov kuchini yo'qotadi

Status = ScreenAccess.Status
OPEN = (Status.PENDING, Status.ACTIVE)


def _person(user: User) -> dict:
    return {'id': str(user.id), 'name': user.get_full_name() or user.username}


def to_dict(access: ScreenAccess) -> dict:
    return {
        'id': str(access.id), 'lesson_id': str(access.lesson_id),
        'teacher': _person(access.teacher), 'student': _person(access.student),
        'control_requested': access.control_requested, 'control': access.control,
        'status': access.status, 'reason': access.reason,
        'expires_at': (access.created_at + REQUEST_TTL).isoformat() if access.status == Status.PENDING else None,
    }


def _notify(access: ScreenAccess) -> None:
    """Holat faqat shu o'qituvchi va o'quvchiga boradi (boshqa o'quvchilar ko'rmaydi)."""
    event = {'type': 'screen_access', 'access': to_dict(access)}

    def send():
        from apps.board import realtime
        for user_id in (access.teacher_id, access.student_id):
            try:
                realtime.send_to_user(access.lesson_id, user_id, event)
            except Exception:  # noqa: BLE001 — realtime xatosi asosiy amalni buzmasin
                logging.getLogger('apps').exception('screen_access broadcast failed')

    transaction.on_commit(send)


def _close(access: ScreenAccess, status: str, reason: str) -> bool:
    """Ochiq yozuvni bir marta yopadi (bir vaqtda ikki tomondan bosilsa ham)."""
    closed = ScreenAccess.objects.filter(pk=access.pk, status__in=OPEN).update(
        status=status, reason=reason, control=False, ended_at=timezone.now(), updated_at=timezone.now())
    if closed:
        access.status, access.reason, access.control = status, reason, False
        _notify(access)
    return bool(closed)


def _revoke_screen(lesson: Lesson, student_id) -> None:
    """Ekran ulashish ruxsatini oladi. Tashkilotchi o'quvchida ruxsat o'z huquqi bo'yicha qoladi."""
    if lesson.host_delegate_id == student_id:
        return
    try:
        asyncio.run(services._revoke_media(lesson.room_name, 'screen', set(), only={f'user-{student_id}'}, mute=False))
    except Exception as exc:  # noqa: BLE001 — o'quvchi chiqib ketgan yoki LiveKit javob bermadi
        logging.getLogger('apps').warning('screen_access: ruxsat olinmadi: %s', exc)


def _is_expired(access: ScreenAccess) -> bool:
    return access.status == Status.PENDING and access.created_at + REQUEST_TTL <= timezone.now()


def _queryset():
    return ScreenAccess.objects.select_related('lesson__course', 'teacher', 'student')


def _get(access_id, **who) -> ScreenAccess:
    access = _queryset().filter(pk=access_id, **who).first()
    if access is None:
        raise NotFound(_("So'rov topilmadi."))
    return access


def request_access(*, teacher: User, lesson_id, student_id, control=False, request=None) -> dict:
    """Faqat kurs o'qituvchisi so'raydi (tashkilotchi o'quvchi emas: o'quvchi boshqa o'quvchining kompyuteriga kira olmaydi)."""
    if not isinstance(control, bool):
        raise ValidationError({'control': _("true yoki false bo'lishi kerak.")})
    lesson = services._get_teacher_lesson(teacher=teacher, lesson_id=lesson_id)
    if lesson.status != Lesson.Status.LIVE:
        raise ValidationError({'detail': _('Dars jonli emas.')})
    student_id = student_id if services._is_uuid(student_id) else None
    student = User.objects.filter(pk=student_id, is_active=True).first()
    if student is None or not lesson.course.enrollments.filter(student=student, status=Enrollment.Status.APPROVED).exists():
        raise ValidationError({'student_id': _("Bu o'quvchi guruhda yo'q.")})
    if not lesson.attendances.filter(student=student, left_at__isnull=True).exists():
        raise ValidationError({'student_id': _("O'quvchi hozir darsda emas.")})
    with transaction.atomic():
        Lesson.objects.select_for_update().get(pk=lesson.pk)  # ikki marta bosilsa ikkita ochiq so'rov qolmasin
        opened = list(_queryset().filter(lesson=lesson, student=student, status__in=OPEN))
        if any(a.status == Status.ACTIVE and (a.control or not control) for a in opened):
            raise ValidationError({'detail': _("O'quvchi ekrani allaqachon ochiq.")})
        for old in opened:
            if old.status == Status.PENDING:
                _close(old, Status.ENDED, 'replaced')
        access = ScreenAccess.objects.create(lesson=lesson, teacher=teacher, student=student, control_requested=control)
        audit.record(action='room.screen_request', actor=teacher, target=lesson,
                     meta={'student_id': str(student.id), 'control': control}, request=request)
        _notify(access)
    return to_dict(access)


def accept(*, student: User, access_id, control=None, request=None) -> dict:
    """O'quvchi rozi bo'ldi. `control` — boshqarishga ham rozimi: aniq `true` yuborilmasa faqat ko'rish ochiladi."""
    if control is not None and not isinstance(control, bool):
        raise ValidationError({'control': _("true yoki false bo'lishi kerak.")})
    access = _get(access_id, student=student)
    lesson = access.lesson
    if access.status != Status.PENDING or _is_expired(access):
        raise ValidationError({'detail': _("So'rov muddati tugagan yoki bekor qilingan.")})
    if lesson.status != Lesson.Status.LIVE:
        raise ValidationError({'detail': _('Dars jonli emas.')})
    if LessonBan.objects.filter(lesson=lesson, student=student).exists():
        raise ValidationError({'detail': _("So'rov muddati tugagan yoki bekor qilingan.")})
    if not services.grant_screen_share_quietly(lesson=lesson, student_id=student.id, request=request):
        raise ValidationError({'detail': _("Jonli dars serveriga ulanib bo'lmadi. Birozdan keyin urinib ko'ring.")})
    allowed = bool(control) and access.control_requested
    with transaction.atomic():
        updated = ScreenAccess.objects.filter(pk=access.pk, status=Status.PENDING).update(
            status=Status.ACTIVE, control=allowed, started_at=timezone.now(), updated_at=timezone.now())
        if updated:
            # "faqat ko'rish" dan "boshqarish" ga o'tildi: eskisi yopiladi, ekran uzilmaydi
            for old in _queryset().filter(lesson=lesson, student=student, status=Status.ACTIVE).exclude(pk=access.pk):
                _close(old, Status.ENDED, 'replaced')
            access.status, access.control = Status.ACTIVE, allowed
            audit.record(action='room.screen_accept', actor=student, target=lesson, meta={'control': allowed}, request=request)
            _notify(access)
    if not updated:  # shu orada o'qituvchi bekor qildi yoki dars tugadi
        if not ScreenAccess.objects.filter(lesson=lesson, student=student, status=Status.ACTIVE).exists():
            _revoke_screen(lesson, student.id)
        raise ValidationError({'detail': _("So'rov muddati tugagan yoki bekor qilingan.")})
    return to_dict(access)


def decline(*, student: User, access_id, request=None) -> dict:
    access = _get(access_id, student=student)
    if access.status == Status.PENDING and _close(access, Status.DECLINED, 'declined'):
        audit.record(action='room.screen_decline', actor=student, target=access.lesson, request=request)
    return to_dict(access)


def stop(*, user: User, access_id, control_only=False, request=None) -> dict:
    """Ikki tomon ham istalgan payt to'xtatadi. `control_only` — boshqarish yopiladi, ekran ko'rinib turadi."""
    access = _queryset().filter(pk=access_id).first()
    if access is None or user.id not in (access.teacher_id, access.student_id):
        raise NotFound(_("So'rov topilmadi."))
    by = 'teacher' if user.id == access.teacher_id else 'student'
    if control_only is True:
        if ScreenAccess.objects.filter(pk=access.pk, status=Status.ACTIVE, control=True).update(control=False, updated_at=timezone.now()):
            access.control = False
            audit.record(action='room.screen_control_stop', actor=user, target=access.lesson, request=request)
            _notify(access)
        return to_dict(access)
    was_active = access.status == Status.ACTIVE
    if _close(access, Status.ENDED, by):
        audit.record(action='room.screen_stop', actor=user, target=access.lesson, meta={'by': by}, request=request)
        if was_active:
            _revoke_screen(access.lesson, access.student_id)
    else:
        access.refresh_from_db(fields=['status', 'reason', 'control'])
    return to_dict(access)


def open_for(*, user: User, lesson_id) -> list[dict]:
    """Sahifa yangilanganda holatni tiklash: o'qituvchi o'z so'rovlarini, o'quvchi o'ziga kelganini ko'radi."""
    field = 'teacher' if user.role == User.Role.TEACHER else 'student'
    rows = _queryset().filter(**{field: user}, lesson_id=lesson_id, lesson__status=Lesson.Status.LIVE, status__in=OPEN)
    return [to_dict(a) for a in rows if not _is_expired(a)]


def end_for(*, lesson_id, reason: str, user_id=None) -> int:
    """Dars tugadi yoki ishtirokchi chiqib ketdi / qayta kirdi / chetlatildi / ulashishni to'xtatdi — ochiq yozuvlar yopiladi.
    LiveKit ruxsatiga bu yerda tegilmaydi: xonadan chiqish va yangi token uni baribir bekor qiladi."""
    from django.db.models import Q

    rows = _queryset().filter(lesson_id=lesson_id, status__in=OPEN)
    if user_id is not None:
        rows = rows.filter(Q(student_id=user_id) | Q(teacher_id=user_id))
    return sum(_close(a, Status.ENDED, reason) for a in rows)
