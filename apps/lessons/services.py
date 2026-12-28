"""Lessons service layer — kurs/dars/yozilish bo'yicha yozuvchi biznes-logika."""
import logging
import uuid
from datetime import timedelta
from datetime import timezone as dt_timezone

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from apps.accounts import selectors as account_selectors
from apps.accounts.models import User
from apps.core import audit
from apps.core.limits import clean_int, limited_text
from apps.core.text import clean_text, minutes_left, parse_moment

from . import selectors
from .models import Attendance, Course, Enrollment, Lesson, LessonReminder, ReminderPref, archive_membership


@transaction.atomic
def create_course(*, teacher: User, request=None, **data) -> Course:
    course = Course.objects.create(teacher=teacher, **data)
    # Har kurs = bitta guruh chat (EduTech.docx) — kurs bilan birga ochiladi
    from apps.chat import services as chat_services
    chat_services.ensure_course_room(course)
    audit.record(action='course.create', actor=teacher, target=course, request=request)
    return course


def _set_lesson_quiz(*, lesson: Lesson, quiz) -> None:
    """`quiz=None` — hozir shu darsga biriktirilgan testni (bo'lsa) ajratadi.
    Boshqa test berilsa — eskisi ajratilib, yangisi biriktiriladi. Serializer
    (`LessonSerializer.validate`) allaqachon tekshirgan: berilgan test bo'sh
    (`lesson=None`) yoki aynan shu darsga tegishli bo'lishi shart edi."""
    from apps.quizzes.models import Quiz

    current = Quiz.objects.filter(lesson=lesson).first()
    if current is not None and current != quiz:
        current.lesson = None
        current.save(update_fields=['lesson'])
    if quiz is not None and quiz.lesson_id != lesson.id:
        quiz.lesson = lesson
        quiz.save(update_fields=['lesson'])


@transaction.atomic
def schedule_lesson(*, teacher: User, course: Course, request=None, quiz=None, **data) -> Lesson:
    if course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs egasi dars qo'sha oladi."))
    lesson = Lesson.objects.create(course=course, **data)
    if quiz is not None:
        _set_lesson_quiz(lesson=lesson, quiz=quiz)
    audit.record(action='lesson.schedule', actor=teacher, target=lesson, request=request)
    return lesson


def is_today(lesson: Lesson) -> bool:
    return timezone.localtime(lesson.starts_at).date() == timezone.localdate()


def notify_today_lesson(*, teacher: User, lesson: Lesson, request=None) -> int:
    """Bugunga qo'shilgan bitta dars (2026-12-06): o'qituvchi formada "o'quvchilarga xabar berish"ni belgilasa, guruhning
    tasdiqlangan o'quvchilariga bildirishnoma + push: "Bugun 18:30 da «Algebra» darsi bo'ladi." Dars bugun bo'lmasa
    yuborilmaydi. Qaytaradi: nechta o'quvchiga yuborildi. Xato dars yaratishni to'xtatmaydi."""
    if not is_today(lesson):
        return 0
    try:
        from apps.notifications.services import send_event

        students = [e.student for e in lesson.course.enrollments.filter(
            status=Enrollment.Status.APPROVED, student__is_active=True,
        ).select_related('student')]
        if not students:
            return 0
        title = lesson.title or lesson.course.title
        at = timezone.localtime(lesson.starts_at).strftime('%H:%M')
        send_event(
            sender=teacher, recipients=students, kind='lesson.scheduled_today',
            description=lambda: _("Bugun {time} da «{title}» darsi bo'ladi.").format(time=at, title=title),
            data={'lesson_id': str(lesson.id), 'course_id': str(lesson.course_id), 'starts_at': lesson.starts_at.isoformat()},
            link_type='lesson', link_id=str(lesson.id), request=request,
        )
        return len(students)
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('today lesson notification failed (%s)', lesson.id)
        return 0


def notify_new_lessons(*, teacher: User, lessons: list, request=None) -> None:
    """Yangi dars(lar) qo'shildi (D16): guruhning tasdiqlangan o'quvchilariga BITTA `lesson.scheduled` hodisasi — ularning
    jadvali/dars ro'yxati jonli yangilanadi (WS + push). Bugungi dars `notify_today_lesson` bilan alohida xabar oladi
    (o'qituvchi tanlasa), shuning uchun u ikki marta yuborilmaydi. Xato dars yaratishni to'xtatmaydi."""
    if not lessons:
        return
    by_course: dict = {}
    for lesson in lessons:  # ommaviy yaratishda darslar turli guruhlarniki bo'lishi mumkin: har guruh o'z o'quvchilariga
        by_course.setdefault(lesson.course_id, []).append(lesson)
    if len(by_course) > 1:
        for group in by_course.values():
            notify_new_lessons(teacher=teacher, lessons=group, request=request)
        return
    try:
        from apps.notifications.services import send_event

        first = min(lessons, key=lambda lesson: lesson.starts_at)
        course = first.course
        students = [e.student for e in course.enrollments.filter(
            status=Enrollment.Status.APPROVED, student__is_active=True,
        ).select_related('student')]
        if not students:
            return
        at = timezone.localtime(first.starts_at).strftime('%d.%m %H:%M')
        text = lambda: ((_("«{course}» guruhiga yangi dars qo'shildi: {time}.") if len(lessons) == 1
                else _("«{course}» guruhiga {n} ta yangi dars qo'shildi (birinchisi {time}).")).format(
            course=course.title, time=at, n=len(lessons)))
        send_event(
            sender=teacher, recipients=students, kind='lesson.scheduled', description=text,
            data={'course_id': str(course.id), 'lesson_ids': [str(lesson.id) for lesson in lessons][:50]},
            link_type='lesson', link_id=str(first.id), request=request,
        )
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('new lesson notification failed')


def schedule_series_from(*, teacher: User, course: Course, starts_at, duration_min: int, recurrence: dict,
                         title: str = '', note: str = '', request=None) -> list:
    """`POST /lessons/` ga `recurrence` berilganda: shu dars (starts_at) hafta kuni va soatida `weeks` hafta davomida
    `weekdays` kunlari takrorlanadi (birinchisi — shu darsning o'zi). Qaytaradi: yaratilgan darslar."""
    from datetime import timedelta

    local = timezone.localtime(starts_at)
    end = local + timedelta(minutes=duration_min)
    if end.date() != local.date():
        raise ValidationError({'recurrence': _("Takrorlanuvchi dars yarim tundan o'tib ketmasligi kerak.")})
    days = sorted(set(recurrence['weekdays']) | {local.weekday()})  # shu darsning o'z kuni seriyaga doim kiradi
    return schedule_recurring(
        teacher=teacher, course=course, days=days, start_time=local.time(), end_time=end.time(),
        weeks=recurrence['weeks'], start_date=local.date(), title=title, note=note, request=request,
    )


def apply_to_series(*, lesson: Lesson, course_id, changes: dict, shift) -> list:
    """`PATCH ?scope=series`: seriyaning hali o'tmagan (rejalashtirilgan) boshqa darslariga ham o'zgarish qo'llanadi;
    `shift` — shu darsning boshlanish vaqti qancha siljigani (hamma darsga bir xil qo'shiladi). `course_id` — seriya guruhi:
    alohida boshqa guruhga ko'chirilgan dars seriya tahririga kirmaydi. Qaytaradi: o'zgargan darslar."""
    others = Lesson.objects.filter(
        recurrence_id=lesson.recurrence_id, course_id=course_id, status=Lesson.Status.SCHEDULED, starts_at__gt=timezone.now(),
    ).exclude(pk=lesson.pk)
    others, now = list(others), timezone.now()
    if shift and any(other.starts_at + shift < now for other in others):
        raise ValidationError({'starts_at': _("Seriyadagi ba'zi darslar o'tgan vaqtga tushib qoladi.")})
    for other in others:
        for field, value in changes.items():
            setattr(other, field, value)
        if shift:
            other.starts_at = other.starts_at + shift
        other.save()
    return others


@transaction.atomic
def cancel_lesson(*, teacher: User, lesson: Lesson, scope: str = 'one', request=None) -> list:
    """Darsni bekor qiladi (o'chirmaydi): `status=cancelled`, jadvalda chizilgan holda qoladi, o'quvchilarga bildirishnoma
    boradi. `scope=series` — shu seriyadagi hamma rejalashtirilgan dars. Faqat rejalashtirilgan dars bekor qilinadi."""
    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi darsni bekor qila oladi."))
    if scope not in ('one', 'series'):
        raise ValidationError({'scope': _("'one' yoki 'series' bo'lishi kerak.")})
    # Holat qulf ostida qayta o'qiladi: parallel ikki so'rov ikkalasi ham "rejalashtirilgan" ko'rib, ikki marta xabar yubormasin
    if scope == 'series' and lesson.recurrence_id:
        # seriyaning hamma qatori BITTA tartibda qulflanadi: ikki darsidan parallel bekor qilish deadlock va ikki xabar berardi
        series = list(Lesson.objects.select_for_update(no_key=True).filter(
            recurrence_id=lesson.recurrence_id, course=lesson.course).order_by('pk'))
        lesson.status = next((row.status for row in series if row.pk == lesson.pk), Lesson.Status.CANCELLED)
        targets = sorted((row for row in series if row.status == Lesson.Status.SCHEDULED), key=lambda row: row.starts_at)
    else:
        lesson.status = Lesson.objects.select_for_update(no_key=True).values_list('status', flat=True).get(pk=lesson.pk)
        targets = [lesson]
    if lesson.status != Lesson.Status.SCHEDULED:
        raise ValidationError({'detail': _("Faqat rejalashtirilgan darsni bekor qilish mumkin.")})
    for target in targets:
        target.status = Lesson.Status.CANCELLED
        target.save(update_fields=['status', 'updated_at'])
    audit.record(
        action='lesson.cancel', actor=teacher, target=lesson,
        meta={'scope': scope, 'count': len(targets)}, request=request,
    )
    _notify_cancelled(teacher, lesson, targets)
    return targets


def _notify_teacher_lesson_finished(lesson: Lesson) -> None:
    """Dars tugaganda o'qituvchiga ilova ichidagi bildirishnoma ("So'nggi faollik" va qo'ng'iroqcha); push yo'q."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    teacher = lesson.course.teacher
    start = timezone.localtime(lesson.began_at).strftime('%H:%M')
    end = timezone.localtime().strftime('%H:%M')
    attended = lesson.attendances.filter(joined_at__isnull=False).count()
    topic = f' — {lesson.title}' if lesson.title else ''
    text = lambda: _("Dars tugadi: %(course)s%(topic)s · %(start)s–%(end)s · %(count)s ta o'quvchi qatnashdi") % {
        'course': lesson.course.title, 'topic': topic, 'start': start, 'end': end, 'count': attended}
    try:
        send_notification(
            sender=teacher, description=text, target_type=Notification.Target.USER, user_id=teacher.id,
            kind='lesson.finished', link_type='lesson', link_id=str(lesson.id),
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy, dars yakuni to'xtamasin
        logging.getLogger('apps').warning('lesson.finished bildirishnomasi yuborilmadi', exc_info=True)


def _notify_cancelled(teacher: User, lesson: Lesson, targets: list) -> None:
    title = lesson.title or lesson.course.title
    when = timezone.localtime(lesson.starts_at).strftime('%d.%m.%Y %H:%M')
    text = (
        f'«{lesson.course.title}»: {when} dagi «{title}» darsi bekor qilindi.' if len(targets) == 1
        else f'«{lesson.course.title}»: {when} dan boshlab {len(targets)} ta dars bekor qilindi.'
    )
    _notify_schedule_change(teacher, lesson, kind='lesson_cancelled', text=text)


def _notify_schedule_change(teacher: User, lesson: Lesson, *, kind: str, text: str) -> None:
    """Guruh o'quvchilariga va tasdiqlangan ota-onalariga (bir ota-ona ikki bolali bo'lsa ham BITTA xabar): bola bekor qilingan
    yoki ko'chirilgan darsga eski vaqtda kelmasligi uchun. Xato asosiy amalni to'xtatmaydi."""
    from apps.accounts.models import ParentChildLink
    from apps.notifications.services import send_event

    students = User.objects.filter(
        is_active=True, enrollments__course=lesson.course, enrollments__status=Enrollment.Status.APPROVED,
    ).distinct()
    parents = User.objects.filter(
        is_active=True, child_links__status=ParentChildLink.Status.APPROVED, child_links__student__in=students,
    ).distinct()
    for recipients in (list(students), list(parents)):
        if not recipients:
            continue
        try:
            with transaction.atomic():
                send_event(
                    sender=teacher, recipients=recipients, kind=kind, description=text,
                    data={'lesson_id': str(lesson.id), 'course_id': str(lesson.course_id)}, link_type='lesson', link_id=str(lesson.id),
                )
        except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
            logging.getLogger('apps').warning('%s bildirishnomasi yuborilmadi', kind, exc_info=True)


def _announce_group_deleted(teacher: User, course: Course) -> None:
    """Guruh yoki klub o'chirilmoqda: a'zolar va ota-onalariga bittadan xabar. A'zolik o'chirilishidan OLDIN chaqiriladi."""
    from apps.accounts.models import ParentChildLink

    student_ids = list(course.enrollments.filter(
        status=Enrollment.Status.APPROVED, student__is_active=True).values_list('student_id', flat=True))
    parent_ids = list(ParentChildLink.objects.filter(
        status=ParentChildLink.Status.APPROVED, student_id__in=student_ids, parent__is_active=True,
    ).values_list('parent_id', flat=True).distinct())
    text, course_id = str(_("«%(title)s» guruhi o'qituvchi tomonidan yopildi.") % {'title': course.title}), str(course.id)

    def send():
        from apps.notifications.services import send_event

        for ids in (student_ids, parent_ids):
            if not ids:
                continue
            try:
                send_event(
                    sender=teacher, recipients=list(User.objects.filter(pk__in=ids)), kind='course_deleted', description=text,
                    data={'course_id': course_id},
                )
            except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
                logging.getLogger('apps').warning('course_deleted bildirishnomasi yuborilmadi', exc_info=True)

    transaction.on_commit(send)


def end_live_rooms(lessons) -> None:
    """Guruh o'chirilganda jonli darslarining xonalari yopiladi (LiveKit xatosi o'chirishni to'xtatmaydi)."""
    from apps.live import services as live_services

    for lesson in lessons:
        if lesson.status == Lesson.Status.LIVE:
            try:
                live_services.end_room(lesson=lesson)
            except Exception:  # noqa: BLE001
                logging.getLogger('apps').exception('group delete: live room stop failed')


def check_lesson_move(*, lesson: Lesson, course, starts_at) -> None:
    """Boshlangan, tugagan yoki bekor qilingan darsning vaqti va guruhi o'zgarmaydi (davomat va hisobotlar shunga bog'langan)."""
    if lesson.status == Lesson.Status.SCHEDULED:
        return
    if starts_at is not None and starts_at != lesson.starts_at:
        raise ValidationError({'starts_at': _("Faqat rejalashtirilgan darsning vaqtini o'zgartirish mumkin.")})
    if course is not None and course.id != lesson.course_id:
        raise ValidationError({'course': _("Faqat rejalashtirilgan darsni boshqa guruhga ko'chirish mumkin.")})


def lesson_rescheduled(*, teacher: User, lesson: Lesson, old_start, moved: list, extended: bool = False) -> None:
    """Dars (yoki seriya) vaqti ko'chdi: eslatmalar yangi vaqt bo'yicha qaytadan yuboriladi, guruhga bitta xabar boradi."""
    ids = [item.pk for item in moved]
    LessonReminder.objects.filter(lesson_id__in=ids).delete()
    ReminderPref.objects.filter(kind=ReminderPref.Kind.LESSON, target_id__in=ids).update(sent_at=None)
    title = lesson.title or lesson.course.title
    old, new = (timezone.localtime(at).strftime('%d.%m.%Y %H:%M') for at in (old_start, lesson.starts_at))
    text = f'«{lesson.course.title}»: «{title}» darsi vaqti o\'zgardi: {old} o\'rniga {new}.'
    if extended:  # oldingi dars cho'zildi
        text = f'«{lesson.course.title}»: «{title}» darsi o\'qituvchi tomonidan {new} ga surildi (avval {old}).'
    if len(moved) > 1:
        text += f' Seriyadagi yana {len(moved) - 1} ta dars ham shuncha vaqtga surildi.'
    transaction.on_commit(lambda: _notify_schedule_change(teacher, lesson, kind='lesson.rescheduled', text=text))


@transaction.atomic
def delete_lesson(*, teacher: User, lesson: Lesson, request=None) -> None:
    """Darsni o'chiradi. Kelgusi dars bo'lsa guruh bekor qilingandagi kabi xabar oladi; jonli darsni avval yakunlash kerak."""
    lesson.status = Lesson.objects.select_for_update().values_list('status', flat=True).get(pk=lesson.pk)
    if lesson.status == Lesson.Status.LIVE:
        raise ValidationError({'detail': _("Dars hozir jonli: avval uni yakunlang.")})
    if lesson.status == Lesson.Status.SCHEDULED and lesson.starts_at > timezone.now():
        transaction.on_commit(lambda: _notify_cancelled(teacher, lesson, [lesson]))
    audit.record(action='lesson.delete', actor=teacher, target=lesson, request=request)
    lesson.delete()


@transaction.atomic
def detach_foreign_work(lessons: list) -> None:
    """Dars boshqa guruhga ko'chirildi: eski guruhga berilgan test, uy vazifasi va materiallar o'sha guruhda qoladi, faqat
    darsdan ajratiladi (aks holda yangi guruh darsida begona guruhning vazifasi ko'rinar edi)."""
    from apps.homework.models import Assignment
    from apps.materials.models import Material
    from apps.quizzes.models import Quiz

    for lesson in lessons:
        for model in (Quiz, Assignment, Material):
            model.objects.filter(lesson=lesson).exclude(course_id=lesson.course_id).update(lesson=None)


def update_lesson_quiz(*, teacher: User, lesson: Lesson, quiz, request=None) -> Lesson:
    """Mavjud darsga testni biriktirish/ajratish (`quiz=None`) — tahrirlashda."""
    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs egasi darsni tahrirlay oladi."))
    _set_lesson_quiz(lesson=lesson, quiz=quiz)
    audit.record(action='lesson.set_quiz', actor=teacher, target=lesson, request=request)
    return lesson


@transaction.atomic
def schedule_recurring(*, teacher: User, course: Course, days: list[int],
                       start_time, end_time, weeks: int, start_date, title: str = '', note: str = '',
                       request=None) -> list[Lesson]:
    """Haftalik jadval asosida ko'plab darslarni bir yo'la yaratadi.

    O'qituvchining BOSHQA kurslari bilan ham (masalan ingliz tili + matematika)
    vaqt ustma-ust tushmasligini tekshiradi — course__teacher bo'yicha, faqat
    joriy kurs emas.
    """
    from datetime import datetime, timedelta

    if course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs egasi dars qo'sha oladi."))
    # to'qnashuv tekshiruvi o'qituvchi bo'yicha navbatga turadi: ikki marta bosilgan tugma ikkita seriya yaratmasin
    User.objects.select_for_update(no_key=True).values_list('pk', flat=True).get(pk=teacher.pk)

    duration_min = int(
        (datetime.combine(start_date, end_time) - datetime.combine(start_date, start_time)).total_seconds() // 60,
    )

    now = timezone.now()
    week_start = start_date - timedelta(days=start_date.weekday())
    slots = []
    for week in range(weeks):
        for day in sorted(set(days)):
            lesson_date = week_start + timedelta(weeks=week, days=day)
            if lesson_date < start_date:
                continue
            slot = timezone.make_aware(datetime.combine(lesson_date, start_time))
            if slot < now:  # bugungi kun uchun soat allaqachon o'tib ketgan bo'lishi mumkin
                continue
            slots.append(slot)

    if not slots:
        raise ValidationError(_("Berilgan parametrlar bo'yicha hech qanday dars yaratilmaydi."))

    existing = list(Lesson.objects.filter(
        course__teacher=teacher,
        status__in=[Lesson.Status.SCHEDULED, Lesson.Status.LIVE],
        starts_at__range=(slots[0] - timedelta(hours=24), slots[-1] + timedelta(minutes=duration_min)),
    ).values('title', 'course__title', 'starts_at', 'duration_min'))

    conflicts = []
    for new_start in slots:
        new_end = new_start + timedelta(minutes=duration_min)
        for ex in existing:
            ex_end = ex['starts_at'] + timedelta(minutes=ex['duration_min'])
            if ex['starts_at'] < new_end and ex_end > new_start:
                conflicts.append({
                    'date': new_start.strftime('%Y-%m-%d'),
                    'time': f"{new_start.strftime('%H:%M')}-{new_end.strftime('%H:%M')}",
                    'existing': ex['title'] or ex['course__title'],
                })
                break

    if conflicts:
        raise ValidationError({'conflicts': conflicts})

    series_id = uuid.uuid4()  # bitta seriyadagi darslarni bog'laydi: butun seriyani tahrirlash/bekor qilish uchun
    recurrence = {'freq': 'weekly', 'weeks': weeks, 'weekdays': sorted(set(days))}
    lessons = Lesson.objects.bulk_create([
        Lesson(
            course=course, title=title, note=note or '', starts_at=s, duration_min=duration_min,
            room_name=f'lesson-{uuid.uuid4().hex[:12]}', recurrence=recurrence, recurrence_id=series_id,
        )
        for s in slots
    ])
    audit.record(
        action='lesson.schedule_recurring', actor=teacher, target=course,
        meta={'count': len(lessons), 'weeks': weeks, 'days': days, 'note': note},
        request=request,
    )
    return lessons


# ---------------------------------------------------------------------------
# Taklif havolasi: o'qituvchi havola yaratadi, o'quvchi kod bilan qo'shiladi
# ---------------------------------------------------------------------------
INVITE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'  # chalkash belgilar (0/O, 1/I) yo'q


def _invite_dict(course: Course) -> dict:
    if not course.invite_code:
        return {'code': None, 'url': None, 'expires_at': None, 'require_approval': course.invite_requires_approval}
    base = getattr(settings, 'INVITE_BASE_URL', '').rstrip('/')
    return {
        'code': course.invite_code, 'url': f'{base}/j/{course.invite_code}',
        'expires_at': course.invite_expires_at, 'require_approval': course.invite_requires_approval,
    }


def _owned_course(user: User, course: Course) -> Course:
    if course.teacher_id != user.id:
        raise PermissionDenied(_("Taklif havolasini faqat kurs o'qituvchisi boshqaradi."))
    return course


def get_invite_link(*, teacher: User, course: Course) -> dict:
    return _invite_dict(_owned_course(teacher, course))


def create_invite_link(*, teacher: User, course: Course, require_approval=None, expires_in_days=None, request=None) -> dict:
    """Yangi havola yaratadi (eskisi bekor bo'ladi). `require_approval` — qo'shilganlar o'qituvchi tasdig'ini kutadi;
    `expires_in_days` — muddat (bo'sh = muddatsiz)."""
    import secrets
    from datetime import timedelta

    _owned_course(teacher, course)
    if expires_in_days not in (None, ''):
        try:
            days = int(expires_in_days)
        except (TypeError, ValueError):
            raise ValidationError({'expires_in_days': _("Son bo'lishi kerak.")}) from None
        if not 1 <= days <= 365:
            raise ValidationError({'expires_in_days': _('1 dan 365 kungacha.')})
        course.invite_expires_at = timezone.now() + timedelta(days=days)
    else:
        course.invite_expires_at = None
    if require_approval is not None:
        course.invite_requires_approval = bool(require_approval)
    while True:
        code = ''.join(secrets.choice(INVITE_ALPHABET) for _unused in range(6))
        if not Course.objects.filter(invite_code=code).exists():
            break
    course.invite_code = code
    course.save(update_fields=['invite_code', 'invite_expires_at', 'invite_requires_approval', 'updated_at'])
    audit.record(action='course.invite_link_create', actor=teacher, target=course, request=request)
    return _invite_dict(course)


def revoke_invite_link(*, teacher: User, course: Course, request=None) -> None:
    _owned_course(teacher, course)
    if course.invite_code:
        course.invite_code = None
        course.invite_expires_at = None
        course.save(update_fields=['invite_code', 'invite_expires_at', 'updated_at'])
        audit.record(action='course.invite_link_revoke', actor=teacher, target=course, request=request)


def _course_by_invite(code) -> Course:
    """Taklif kodi bo'yicha guruh; kod yo'q, bekor qilingan yoki muddati tugagan bo'lsa xato."""
    code = clean_text(code, 'code').upper()
    course = Course.objects.filter(invite_code=code, is_active=True).select_related('teacher').first() if code else None
    if course is None:
        raise NotFound(_('Taklif havolasi topilmadi yoki bekor qilingan.'))
    if course.invite_expires_at and course.invite_expires_at < timezone.now():
        raise ValidationError({'detail': _('Taklif havolasining muddati tugagan.')})
    return course


def invite_preview(*, student: User, code) -> dict:
    """Qo'shilishdan OLDIN: kod qaysi guruhniki. Hech narsa yozmaydi. Faqat o'quvchiga (`join_by_code` kabi)."""
    if student.role != User.Role.STUDENT:
        raise PermissionDenied(_("Havola orqali faqat o'quvchi qo'shiladi."))
    course = _course_by_invite(code)
    mine = Enrollment.objects.filter(course=course, student=student).first()
    return {
        'course_id': str(course.id),
        'title': course.title,
        'subject': course.subject,
        'teacher_name': course.teacher.get_full_name() or course.teacher.username,
        'requires_approval': course.invite_requires_approval,
        'my_status': mine.status if mine else None,
    }


def own_requests_for(user: User):
    """O'quvchining o'zi yuborgan, o'qituvchi javobini kutayotgan so'rovlari (takliflar `invitations_for` da)."""
    return (Enrollment.objects
            .filter(student=user, status=Enrollment.Status.PENDING, invited_by__isnull=True, course__is_active=True)
            .select_related('student', 'course')
            .order_by('-created_at'))


@transaction.atomic
def join_by_code(*, student: User, code: str, request=None) -> dict:
    """O'quvchi kod bilan guruhga qo'shiladi: `{course_id, status: joined | pending}`."""
    if student.role != User.Role.STUDENT:
        raise PermissionDenied(_("Havola orqali faqat o'quvchi qo'shiladi."))
    course = _course_by_invite(code)
    target = Enrollment.Status.PENDING if course.invite_requires_approval else Enrollment.Status.APPROVED
    enrollment, created = Enrollment.objects.get_or_create(course=course, student=student, defaults={'status': target})
    accepted = False
    if enrollment.status == Enrollment.Status.PENDING and (enrollment.invited_by_id or target == Enrollment.Status.APPROVED):
        # o'qituvchi taklif qilgan (havola — rozilik) yoki havola endi tasdiq talab qilmaydi: eski so'rov osilib qolmaydi
        accepted = True
        enrollment.status = Enrollment.Status.APPROVED
        enrollment.save(update_fields=['status'])
    elif enrollment.status == Enrollment.Status.DECLINED and enrollment.invited_by_id:
        # taklifni o'quvchining O'ZI rad etgan edi, endi havola bilan qo'shilmoqchi: oddiy yangi so'rov kabi
        accepted = True
        enrollment.status, enrollment.invited_by = target, None
        enrollment.save(update_fields=['status', 'invited_by'])
    if enrollment.status == Enrollment.Status.DECLINED:
        raise PermissionDenied(_("Bu guruhga qo'shilish so'rovingiz rad etilgan."))
    if created or accepted:
        audit.record(
            action='course.join_by_link', actor=student, target=course,
            meta={'status': enrollment.status}, request=request,
        )
        _notify_joined(course, student, enrollment.status)
    return {
        'course_id': str(course.id),
        'status': 'joined' if enrollment.status == Enrollment.Status.APPROVED else 'pending',
    }


def _notify_joined(course: Course, student: User, status: str) -> None:
    """O'qituvchiga: "X guruhga qo'shildi" (yoki so'rov yubordi)."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    name = student.get_full_name() or student.username
    verb = (lambda: _("qo'shildi")) if status == Enrollment.Status.APPROVED else (lambda: _("qo'shilish so'rovini yubordi"))
    try:
        send_notification(
            sender=student, target_type=Notification.Target.USER, user_id=course.teacher_id, kind='member_joined',
            description=lambda: _('%(name)s «%(course)s» guruhiga havola orqali %(verb)s.') % {'name': name, 'course': course.title, 'verb': verb()},
            link_type='course', link_id=str(course.id),
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logging.getLogger('apps').warning('member_joined bildirishnomasi yuborilmadi', exc_info=True)


def _get_course(course_id) -> Course:
    try:
        return Course.objects.get(pk=course_id, is_active=True)
    except (Course.DoesNotExist, ValueError):
        raise NotFound(_('Kurs topilmadi.'))


def _resolve_student_ref(student_ref: str) -> User:
    """O'quvchini login yoki taklif kodi bo'yicha topadi (o'qituvchi biriktirishi uchun)."""
    from apps.accounts.services import find_by_username

    student_ref = clean_text(student_ref, 'student')
    student = find_by_username(User.objects.filter(role=User.Role.STUDENT), student_ref)
    if student is None:
        student = User.objects.filter(role=User.Role.STUDENT, invite_code=student_ref.upper()).first()
    if student is None:
        raise NotFound(_("Bunday login yoki taklif kodli o'quvchi topilmadi."))
    return student


def _resolve_enroll_target(*, course: Course, by_user: User, student_id=None, student_ref=None) -> User:
    """Kimni yozish/chiqarish mumkinligini aniqlaydi — enroll va unenroll uchun bitta qoida."""
    if by_user.role == User.Role.STUDENT:
        return by_user
    if by_user.role == User.Role.PARENT:
        if not student_id or not account_selectors.is_linked(by_user, student_id):
            raise PermissionDenied(_("Bu o'quvchi sizga bog'lanmagan."))
        return User.objects.get(pk=student_id)
    if by_user.role == User.Role.TEACHER:
        if course.teacher_id != by_user.id:
            raise PermissionDenied(_("Faqat o'z kursingizga o'quvchi biriktira olasiz."))
        if student_id:
            try:
                return User.objects.get(pk=student_id, role=User.Role.STUDENT)
            except (User.DoesNotExist, ValueError):
                raise NotFound(_("O'quvchi topilmadi."))
        if not student_ref:
            raise NotFound(_("O'quvchi login yoki taklif kodini kiriting."))
        return _resolve_student_ref(student_ref)
    raise PermissionDenied(_("Faqat o'quvchi, ota-ona yoki kurs o'qituvchisi yoza oladi."))


def _teacher_knows(teacher: User, student: User) -> bool:
    """O'quvchi shu o'qituvchining boshqa guruhida allaqachon (APPROVED) o'qiydi — u bilan munosabat bor."""
    return Enrollment.objects.filter(course__teacher=teacher, student=student, status=Enrollment.Status.APPROVED).exists()


@transaction.atomic
def enroll(
    *, course_id, by_user: User, student_id=None, student_ref=None, request=None, trusted: bool = False,
) -> tuple[Enrollment, bool]:
    """O'quvchi/ota-ona yozilish SO'ROVI yuboradi (pending, o'qituvchi tasdiqlaydi). O'qituvchi qo'shsa (2026-12-06 audit):
    o'quvchi uning boshqa guruhida o'qisa, o'zi so'rov yuborgan bo'lsa yoki hisobni o'qituvchining o'zi yaratgan bo'lsa (`trusted`) —
    darhol APPROVED; aks holda TAKLIF (`PENDING` + `invited_by`): o'quvchi yoki tasdiqlangan ota-onasi qabul qilguncha o'quvchi
    guruhga kirmaydi va o'qituvchi unga so'rovsiz yoza olmaydi. O'quvchi taklif qilingan guruhga o'zi yozilsa — taklif qabul qilinadi."""
    course = _get_course(course_id)
    student = _resolve_enroll_target(
        course=course, by_user=by_user, student_id=student_id, student_ref=student_ref,
    )
    existing = Enrollment.objects.select_for_update().filter(course=course, student=student).first()
    if existing is not None and existing.status == Enrollment.Status.APPROVED:
        return existing, False
    if by_user.role != User.Role.TEACHER and not course.is_listed and not (existing is not None and existing.invited_by_id):
        # Yopiq guruh katalogda ko'rinmaydi va so'rov qabul qilmaydi: faqat taklif havolasi yoki o'qituvchi taklifi bilan
        raise PermissionDenied(_("Bu yopiq guruh: unga faqat taklif havolasi orqali qo'shilish mumkin."))
    pending = existing is not None and existing.status == Enrollment.Status.PENDING
    invited_by = None
    if by_user.role == User.Role.TEACHER:
        student_asked = pending and existing.invited_by_id is None
        if trusted or student_asked or _teacher_knows(by_user, student):
            target_status = Enrollment.Status.APPROVED
        elif existing is not None and existing.status == Enrollment.Status.DECLINED and existing.invited_by_id:
            raise ValidationError({'detail': _("O'quvchi taklifni rad etgan. U guruhga taklif havolasi orqali qo'shilishi mumkin.")})
        else:
            target_status, invited_by = Enrollment.Status.PENDING, by_user
    elif pending and existing.invited_by_id:  # o'qituvchi taklif qilgan guruhga o'quvchi/ota-ona o'zi yozilyapti — rozilik
        target_status, invited_by = Enrollment.Status.APPROVED, existing.invited_by
    else:
        target_status = Enrollment.Status.PENDING
    created = existing is None
    if created:
        try:
            with transaction.atomic():  # savepoint: parallel (ikki marta bosish) so'rov yozuvni allaqachon yaratgan bo'lishi mumkin
                enrollment = Enrollment.objects.create(course=course, student=student, status=target_status, invited_by=invited_by)
        except IntegrityError:
            return Enrollment.objects.get(course=course, student=student), False
        audit.record(
            action='course.enroll', actor=by_user, target=course,
            meta={'student_id': str(student.id), 'status': enrollment.status, 'invited': invited_by is not None}, request=request,
        )
    else:
        enrollment = existing
        if (enrollment.status, enrollment.invited_by_id) != (target_status, getattr(invited_by, 'pk', None)):
            # rad etilgan so'rov qayta yuborilsa yana pending; o'qituvchi biriktirsa approved yoki taklif
            enrollment.status, enrollment.invited_by = target_status, invited_by
            enrollment.save(update_fields=['status', 'invited_by'])
    if enrollment.status == Enrollment.Status.PENDING and enrollment.invited_by_id and (created or not pending):
        transaction.on_commit(lambda: _notify_invited(enrollment))
    # O'quvchi/ota-ona katalogdan so'rov yubordi (taklif emas): o'qituvchi bilmay qolmasin — yangi so'rov bo'lsagina (takroriy
    # bosish ikkinchi xabar yubormaydi)
    if enrollment.status == Enrollment.Status.PENDING and not enrollment.invited_by_id and (created or not pending):
        transaction.on_commit(lambda: _notify_requested(enrollment, by_user))
    return enrollment, created


def _notify_requested(enrollment: Enrollment, by_user: User) -> None:
    """O'qituvchiga: "X «guruh» guruhiga qo'shilish so'rovini yubordi" (`link_type: course`; so'rovlar `GET courses/requests/` da)."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    student = enrollment.student
    name = student.get_full_name() or student.username
    by = '' if by_user.id == student.id else _(' (ota-onasi orqali)')
    try:
        send_notification(
            sender=by_user, target_type=Notification.Target.USER, user_id=enrollment.course.teacher_id,
            kind='enrollment.requested',
            description=lambda: _("%(student)s «%(title)s» guruhiga qo'shilish so'rovini yubordi%(by)s.") % {
                'student': name, 'title': enrollment.course.title, 'by': by,
            },
            link_type='course', link_id=str(enrollment.course_id),
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logging.getLogger('apps').warning('enrollment.requested bildirishnomasi yuborilmadi', exc_info=True)


def _invitation_audience(student: User) -> list:
    """Taklif kimga ko'rinadi va kim javob bera oladi: o'quvchining o'zi va tasdiqlangan ota-onalari."""
    from apps.accounts.models import ParentChildLink

    parents = ParentChildLink.objects.filter(student=student, status=ParentChildLink.Status.APPROVED).values_list('parent_id', flat=True)
    return [student.pk, *parents]


def _notify_invited(enrollment: Enrollment) -> None:
    from apps.notifications.services import send_event

    teacher = enrollment.invited_by
    name = (teacher.get_full_name() or teacher.username) if teacher else ''
    try:
        send_event(
            sender=teacher, recipients=User.objects.filter(pk__in=_invitation_audience(enrollment.student), is_active=True),
            kind='enrollment.invited',
            description=lambda: _("%(teacher)s o'qituvchi %(student)s ni «%(title)s» guruhiga taklif qildi.") % {
                'teacher': name, 'student': enrollment.student.get_full_name() or enrollment.student.username,
                'title': enrollment.course.title,
            },
            data={'enrollment_id': str(enrollment.pk), 'course_id': str(enrollment.course_id)},
            link_type='enrollment_invitation', link_id=str(enrollment.pk),
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logging.getLogger('apps').warning('enrollment.invited bildirishnomasi yuborilmadi', exc_info=True)


def invitations_for(user: User):
    """O'quvchiga (o'ziga) yoki ota-onaga (tasdiqlangan farzandlariga) kelgan, javob kutayotgan o'qituvchi takliflari."""
    from apps.accounts.models import ParentChildLink

    qs = Enrollment.objects.filter(status=Enrollment.Status.PENDING, invited_by__isnull=False, course__is_active=True)
    if user.role == User.Role.STUDENT:
        qs = qs.filter(student=user)
    elif user.role == User.Role.PARENT:
        qs = qs.filter(student_id__in=ParentChildLink.objects.filter(
            parent=user, status=ParentChildLink.Status.APPROVED).values('student_id'))
    else:
        return Enrollment.objects.none()
    return qs.select_related('course', 'course__teacher', 'student', 'invited_by').order_by('-created_at')


@transaction.atomic
def respond_invitation(*, user: User, enrollment_id, action: str, request=None) -> Enrollment:
    """O'quvchi yoki tasdiqlangan ota-ona o'qituvchi taklifini qabul qiladi (`accept`) yoki rad etadi (`decline`)."""
    if action not in ('accept', 'decline'):
        raise ValidationError({'action': _("accept yoki decline bo'lishi kerak.")})
    enrollment = invitations_for(user).select_for_update(of=('self',)).filter(pk=enrollment_id).first() \
        if _is_uuid(enrollment_id) else None
    if enrollment is None:
        raise NotFound(_('Taklif topilmadi.'))
    enrollment.status = Enrollment.Status.APPROVED if action == 'accept' else Enrollment.Status.DECLINED
    enrollment.save(update_fields=['status'])
    audit.record(
        action=f'course.invitation_{action}', actor=user, target=enrollment.course,
        meta={'student_id': str(enrollment.student_id)}, request=request,
    )
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    who = enrollment.student.get_full_name() or enrollment.student.username
    text = lambda: (_("%(student)s «%(title)s» guruhiga taklifni qabul qildi.") if action == 'accept'
            else _("%(student)s «%(title)s» guruhiga taklifni rad etdi.")) % {'student': who, 'title': enrollment.course.title}
    try:
        send_notification(
            sender=user, target_type=Notification.Target.USER, user_id=enrollment.course.teacher_id,
            kind=f'enrollment.invitation_{"accepted" if action == "accept" else "declined"}', description=text,
            link_type='course', link_id=str(enrollment.course_id),
        )
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').warning('taklif javobi bildirishnomasi yuborilmadi', exc_info=True)
    return enrollment


def _is_uuid(value) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


@transaction.atomic
def respond_enrollment(*, teacher: User, enrollment_id, action: str, request=None) -> Enrollment:
    """O'qituvchi yozilish so'rovini tasdiqlaydi yoki rad etadi."""
    try:
        enrollment = Enrollment.objects.select_for_update(of=('self',)).select_related('course').get(pk=enrollment_id)
    except (Enrollment.DoesNotExist, ValueError):
        raise NotFound(_("So'rov topilmadi."))
    if enrollment.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi so'rovga javob beradi."))
    if enrollment.invited_by_id and enrollment.status == Enrollment.Status.PENDING:
        raise ValidationError({'detail': _("Bu sizning taklifingiz: o'quvchi yoki ota-onasi javob beradi.")})
    if action not in ('approve', 'decline'):
        raise NotFound(_("Amal noto'g'ri: approve yoki decline."))
    if action == 'approve' and enrollment.invited_by_id and enrollment.status == Enrollment.Status.DECLINED:
        raise ValidationError({'detail': _("O'quvchi taklifni rad etgan. U guruhga taklif havolasi orqali qo'shilishi mumkin.")})
    if action == 'decline' and enrollment.status == Enrollment.Status.APPROVED:
        raise ValidationError({'detail': _("O'quvchi allaqachon guruhda. Uni guruh a'zolari ro'yxatidan chiqaring.")})
    new_status = Enrollment.Status.APPROVED if action == 'approve' else Enrollment.Status.DECLINED
    changed = enrollment.status != new_status
    enrollment.status = new_status
    enrollment.save(update_fields=['status'])
    audit.record(
        action=f'course.enroll_{action}', actor=teacher, target=enrollment.course,
        meta={'student_id': str(enrollment.student_id)}, request=request,
    )
    if changed:
        _notify_enrollment_decision(enrollment, teacher)
    return enrollment


def _notify_enrollment_decision(enrollment: Enrollment, teacher: User) -> None:
    """O'quvchiga: "«X» guruhiga qo'shilish so'rovingiz tasdiqlandi / rad etildi" (2026-12-06), push bilan.
    `link_type: course` — frontend kurslar va chat ro'yxatini qayta so'raydi, guruh darhol ko'rinadi. Faqat holat haqiqatan
    o'zgarganda (takroriy bosish ikkinchi xabar yubormaydi). Xato asosiy amalni to'xtatmaydi."""
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    approved = enrollment.status == Enrollment.Status.APPROVED
    title = enrollment.course.title
    description = lambda: (_("«%(title)s» guruhiga qo'shilish so'rovingiz tasdiqlandi.") if approved
                   else _("«%(title)s» guruhiga qo'shilish so'rovingiz rad etildi.")) % {'title': title}
    try:
        send_notification(
            sender=teacher, target_type=Notification.Target.USER, user_id=enrollment.student_id,
            kind='enrollment.approved' if approved else 'enrollment.declined', description=description,
            link_type='course', link_id=str(enrollment.course_id),
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logging.getLogger('apps').warning('enrollment qaror bildirishnomasi yuborilmadi', exc_info=True)
    if approved:  # tasdiqlangan ota-ona ham biladi: bola guruhga qabul qilindi (rad etilgani ota-onani bezovta qilmaydi)
        try:
            from apps.accounts.models import ParentChildLink
            from apps.notifications.services import send_event

            parents = list(User.objects.filter(
                is_active=True, child_links__student_id=enrollment.student_id, child_links__status=ParentChildLink.Status.APPROVED,
            ).distinct())
            if parents:
                student = enrollment.student
                send_event(
                    sender=teacher, recipients=parents, kind='enrollment.approved',
                    description=lambda: _("%(student)s «%(title)s» guruhiga qabul qilindi.") % {
                        'student': student.get_full_name() or student.username, 'title': title,
                    },
                    data={'student_id': str(student.id), 'course_id': str(enrollment.course_id)},
                    link_type='course', link_id=str(enrollment.course_id),
                )
        except Exception:  # noqa: BLE001
            logging.getLogger('apps').warning('enrollment.approved ota-onaga yuborilmadi', exc_info=True)


def _leave_live_rooms(course_id, student_id) -> None:
    from apps.core import background
    from apps.live.services import leave_live_rooms
    from apps.voice.services import leave_live_rooms as leave_voice_rooms

    background.run(leave_live_rooms, course_id=course_id, student_id=student_id)
    background.run(leave_voice_rooms, course_id=course_id, student_id=student_id)
    try:
        from apps.board.realtime import close_for_user

        for lesson_id in Lesson.objects.filter(course_id=course_id, status=Lesson.Status.LIVE).values_list('pk', flat=True):
            close_for_user(lesson_id, student_id)
    except Exception:  # noqa: BLE001 — a'zolik allaqachon o'chirilgan, signal uni to'xtatmaydi
        logging.getLogger('apps').warning('doska ulanishi yopilmadi', exc_info=True)


@transaction.atomic
def unenroll(*, course_id, by_user: User, student_id=None, request=None) -> bool:
    """Yozuvni bekor qilish — o'quvchi o'zini, ota-ona bolasini, o'qituvchi o'z kursidan chiqaradi."""
    course = _get_course(course_id)
    student = _resolve_enroll_target(course=course, by_user=by_user, student_id=student_id)
    rows = list(Enrollment.objects.filter(course=course, student=student))
    archive_membership(rows)
    deleted, _details = Enrollment.objects.filter(course=course, student=student).delete()
    if deleted:
        audit.record(
            action='course.unenroll', actor=by_user, target=course,
            meta={'student_id': str(student.id)}, request=request,
        )
        # Guruh chatidagi ALLAQACHON ochiq WebSocket ulanishi bo'lsa — o'zini
        # yopsin (ruxsat faqat yangi so'rovda tekshiriladi, ochiq soket buni
        # bilmaydi). Xato bo'lsa ham unenroll o'zi muvaffaqiyatli qolaveradi.
        after_member_removed(course, student, by_user)
    return bool(deleted)


def after_member_removed(course: Course, student: User, by_user: User) -> None:
    """A'zolik o'chirilgach: ochiq jonli xona, doska va chat ulanishlari yopiladi, o'qituvchi chiqargan bo'lsa o'quvchiga xabar."""
    if by_user.role == User.Role.TEACHER:
        transaction.on_commit(lambda: _notify_removed(by_user, course, student))
    transaction.on_commit(lambda: _leave_live_rooms(course.id, student.id))
    try:
        from apps.chat import realtime as chat_realtime
        chat_realtime.broadcast_member_removed(course.id, student.id)
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').exception('member_removed broadcast failed')


def _notify_removed(teacher: User, course: Course, student: User) -> None:
    """O'quvchiga: o'qituvchi uni guruhdan chiqardi (avval jimgina yo'qolardi)."""
    from apps.notifications.services import send_event

    try:
        send_event(
            sender=teacher, recipients=[student], kind='enrollment.removed',
            description=lambda: _("Siz «%(title)s» guruhidan chiqarildingiz.") % {'title': course.title},
            data={'course_id': str(course.id)}, link_type='course', link_id=str(course.id),
        )
    except Exception:  # noqa: BLE001 — bildirishnoma ixtiyoriy
        logging.getLogger('apps').warning('enrollment.removed bildirishnomasi yuborilmadi', exc_info=True)


def announce_course_updated(course: Course, request=None) -> None:
    """Guruh/klub rasmi, nomi yoki tavsifi o'zgardi — a'zolarning ochiq ekranlari sahifani yangilamasdan yangilanadi."""
    from apps.chat.models import ChatRoom
    from apps.chat.realtime import announce_room_updated

    room = ChatRoom.objects.filter(kind=ChatRoom.Kind.COURSE, course_id=course.pk).first()
    if room is not None:
        announce_room_updated(room, request)


@transaction.atomic
def delete_course(*, teacher: User, course: Course, request=None) -> None:
    """Guruhni (kursni) o'chiradi — barcha a'zolar chiqib ketadi, chat/doska/video/material
    ma'lumotlari BUTUNLAY o'chadi (fayllar diskdan ham). Davomat va baholar tarix
    sifatida saqlanadi — shu sabab Kurs/Dars o'zi faqat soft-delete qilinadi
    (Attendance/LessonRating shularga CASCADE FK bilan bog'langan)."""
    if course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs egasi guruhni o'chira oladi."))

    _announce_group_deleted(teacher, course)
    lessons = list(course.lessons.all())
    lesson_ids = [lesson.id for lesson in lessons]

    # Jonli darslar bo'lsa — xonani to'xtatishga urinamiz (best-effort,
    # LiveKit muammosi o'chirishni to'xtatmasin). Yozuv endi brauzer-tomon
    # boshqariladi — bu yerda alohida to'xtatish shart emas.
    end_live_rooms(lessons)

    # Video yozuvlar — fayl + baza yozuvi butunlay o'chadi
    from .models import LessonRecording
    for recording in LessonRecording.objects.filter(lesson_id__in=lesson_ids):
        # fayl commit'dan keyin o'chadi: keyingi qadamda xato bo'lsa yozuv ham, fayli ham qoladi
        transaction.on_commit(lambda r=recording: remove_recording_files(r), robust=True)
        recording.delete()

    # Doska — chizmalar, chizish ruxsatlari, o'chirish jurnali + PDF fayllar
    from pathlib import Path

    from django.conf import settings as dj_settings

    from apps.board.models import BoardErase, BoardGrant, BoardSheet
    BoardSheet.objects.filter(lesson_id__in=lesson_ids).delete()
    BoardGrant.objects.filter(lesson_id__in=lesson_ids).delete()
    BoardErase.objects.filter(lesson_id__in=lesson_ids).delete()
    boards_dir = Path(dj_settings.BASE_DIR) / 'private' / 'boards'
    for lesson_id in lesson_ids:
        pdf_path = boards_dir / f'{lesson_id}.pdf'
        if pdf_path.exists():
            pdf_path.unlink()

    # Chat — guruh xonasi + barcha xabarlar (biriktirilgan fayllar diskdan ham) butunlay o'chadi
    from apps.chat.models import ChatRoom
    room = ChatRoom.objects.filter(kind=ChatRoom.Kind.COURSE, course=course).first()
    if room is not None:
        from apps.chat import realtime as chat_realtime
        from apps.chat import services as chat_services
        chat_realtime.announce_room_deleted(room)  # a'zolik o'chirilishidan oldin
        names = chat_services.room_file_names(room)
        room.delete()
        chat_services.delete_unused_files(names)  # boshqa chatga uzatilgan fayl qoladi

    # Materiallar — o'qituvchi yuklagan fayllar yozuvi va diskdagi nusxasi bilan
    from apps.materials.services import delete_for_course
    delete_for_course(course)

    # A'zolik — barcha userlar guruhdan chiqib ketadi (kim, qachondan a'zo bo'lgani tarixda qoladi, klub o'chirilganidagidek)
    archive_membership(list(course.enrollments.all()))
    course.enrollments.all().delete()

    # Kurs/darslar — SOFT delete (Attendance/LessonRating tarixi saqlanishi uchun)
    course.lessons.update(is_deleted=True, deleted_at=timezone.now())
    course.delete()

    audit.record(
        action='course.delete', actor=teacher, target=course,
        meta={'lesson_count': len(lesson_ids)}, request=request,
    )


@transaction.atomic
def finish_lesson(*, teacher: User, lesson: Lesson, recording_title: str = '', request=None, post_recording: bool = True) -> Lesson:
    """Darsni yakunlash — davomatlar yopiladi, doska PDF chatga tushadi,
    video yozuv to'xtatilib O'QITUVCHI BERGAN NOM bilan guruh chatga e'lon qilinadi."""
    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat o'qituvchi darsni tugata oladi."))
    # holat qulf ostida qayta o'qiladi: ikki marta bosilgan tugma yoki avtomatik yakunlash bilan bir payt kelgan so'rov
    # eskirgan `live` ni ko'rib, xabar va doska PDF'ini ikki marta yubormasin
    lesson.status = Lesson.objects.select_for_update(no_key=True).values_list('status', flat=True).get(pk=lesson.pk)
    if lesson.status == Lesson.Status.CANCELLED:
        raise ValidationError({'detail': _("Bekor qilingan darsni tugatib bo'lmaydi.")})
    recording_title = limited_text(recording_title, 'recording_title', 200)  # dars yakunlanishidan oldin tekshiriladi
    was_finished = lesson.status == Lesson.Status.FINISHED
    lesson.status = Lesson.Status.FINISHED
    lesson.host_delegate = None  # tashkilotchi faqat jonli dars davomida
    lesson.save(update_fields=['status', 'host_delegate'])
    if not was_finished and lesson.live_started_at:  # qo'lda va avtomatik yopilishda bir marta
        _notify_teacher_lesson_finished(lesson)
    lesson.attendances.filter(left_at__isnull=True).update(left_at=timezone.now())
    # vaqti kelmagan tekshiruvlar o'quvchiga ko'rsatilmaydi — "0/3" bo'lib sanalmasin
    lesson.attention_checks.filter(due_at__gt=timezone.now(), answered_at__isnull=True).delete()
    # Quyidagi yordamchi qadamlar xatoni yutadi, shuning uchun har biri o'z savepoint'ida: Postgres'da yutilgan baza xatosi
    # butun tranzaksiyani buzib, "dars tugadi" javobi bilan birga hammasini jimgina bekor qilar edi
    try:  # dars tugadi, hali kirmagan o'quvchilarning ota-onalariga "darsga kelmadi" (takrorlanmaydi)
        if lesson.live_started_at:
            with transaction.atomic():
                notify_absent_students(lesson)
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('attendance.missed notify failed')
    try:  # ochiq ekran ko'rish/boshqarish dars bilan birga yopiladi
        from apps.live import screen_access
        with transaction.atomic():
            screen_access.end_for(lesson_id=lesson.id, reason='lesson_ended')
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('screen access close failed')
    # Guruh chatga "jonli dars tugadi" signali (Telegram uslubidagi chiziq yo'qoladi)
    try:
        from apps.chat import realtime as chat_realtime
        with transaction.atomic():
            chat_realtime.broadcast_lesson_ended(lesson)
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('lesson_ended broadcast failed')
    # Video xonani ham yopamiz: aks holda o'quvchilar o'qituvchi chiqib ketgach ham xonada qolib ketardi (2026-10-30).
    # Testlarda (BACKGROUND_ASYNC=0) LiveKit yo'q — o'tkazib yuboriladi.
    from django.conf import settings
    if getattr(settings, 'BACKGROUND_ASYNC', False):
        try:
            from apps.live import services as live_services
            live_services.schedule_room_close(lesson.room_name)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger('apps').exception('room close scheduling failed')
    # Doska lentasi -> PDF -> guruh chat (EduTech.docx). Xato yakunlashni to'xtatmaydi.
    try:
        from apps.board import services as board_services
        if not was_finished:  # qayta yakunlash chatga ikkinchi nusxa tashlamaydi (`send-to-chat` qo'lda qoladi)
            with transaction.atomic():
                board_services.publish_board_pdf(lesson)
    except Exception:  # noqa: BLE001 — PDF muammosi dars yakunidan muhimroq emas
        import logging
        logging.getLogger('apps').exception('board pdf publish failed')
    # Video yozuv nomi: o'qituvchi bergan nomni saqlab qo'yamiz — brauzer
    # video/audio yuklashni HALI tugatmagan bo'lishi mumkin (chunked
    # upload + birlashtirish asinxron davom etadi), shuning uchun guruh
    # chatga e'lon BU YERDA emas, balki fayl haqiqatan tayyor bo'lgan
    # paytda (apps.live.services.maybe_start_merge/finalize_single_side
    # muvaffaqiyatli tugaganda) yuboriladi.
    try:
        from .models import LessonRecording
        with transaction.atomic():
            # O'qituvchi "yozilmasin" degan (yoki tanlamagan) va hech narsa yozilmagan darsda "Xatolik" li bo'sh yozuv ochilmaydi
            unwanted = lesson.record_mode in (Lesson.RecordMode.OFF, Lesson.RecordMode.ASK)
            if not unwanted or LessonRecording.objects.filter(lesson=lesson).exists():
                recording, _created = LessonRecording.objects.get_or_create(lesson=lesson)
                title = recording_title or lesson.title or lesson.course.title
                recording.title = title[:200]
                recording.ended_at = timezone.now()
                recording.post_to_chat = bool(post_recording)  # yozuv tayyor bo'lgach guruhga avtomatik tushsinmi
                recording.save(update_fields=['title', 'ended_at', 'post_to_chat', 'updated_at'])
            if settings.RECORDINGS_LOCAL:  # fayllar boshqa serverda bo'lsa, buni u yerdagi `recover_recordings` bajaradi
                from apps.live import services as live_services
                # brauzer yozuvni dars tugashidan OLDIN yakunlagan bo'lishi mumkin — o'shanda birlashtirish shu yerda boshlanadi
                transaction.on_commit(lambda: live_services.maybe_start_merge(lesson.id), robust=True)
        from apps.live import egress
        if egress.enabled():  # server yozuvi to'xtatiladi (fayl yopiladi); ulash va e'lonni `sync_egress` bajaradi
            from apps.core import background
            transaction.on_commit(lambda: background.run(egress.stop, lesson.room_name), robust=True)
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger('apps').exception('recording finalize failed')
    audit.record(action='lesson.finish', actor=teacher, target=lesson, request=request)
    return lesson


ENDING_WARNING_BEFORE = timedelta(minutes=10)
EXTEND_OPTIONS = [10, 15, 20]  # o'qituvchiga taklif qilinadigan tayyor variantlar (qo'lda boshqa son ham yozadi)


@transaction.atomic
def extend_lesson(*, teacher: User, lesson: Lesson, minutes, current_duration_min=None, request=None):
    """Jonli darsni `minutes` daqiqaga uzaytiradi va ustiga chiqib qolgan keyingi darslarni shuncha suradi.

    `current_duration_min` — mijoz ko'rib turgan davomiylik: mos kelmasa (tugma ikki marta bosilgan yoki javob yo'qolib
    so'rov qayta yuborilgan) hech narsa o'zgarmaydi. Qaytaradi: (dars, [(surilgan dars, eski vaqti)])."""
    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat o'qituvchi darsni uzaytira oladi."))
    limit = settings.LESSON_MAX_DURATION_MIN
    minutes = clean_int(minutes, 'minutes', low=1, high=limit)
    if minutes is None:
        raise ValidationError({'minutes': _("Necha daqiqaga uzaytirishni yuboring.")})
    seen = clean_int(current_duration_min, 'current_duration_min', low=1, high=100_000)
    locked = Lesson.objects.select_for_update(no_key=True).get(pk=lesson.pk)
    lesson.status, lesson.duration_min, lesson.starts_at = locked.status, locked.duration_min, locked.starts_at
    if lesson.status != Lesson.Status.LIVE:
        raise ValidationError({'detail': _("Faqat jonli darsni uzaytirish mumkin.")})
    if seen is not None and seen != lesson.duration_min:
        return lesson, []
    if lesson.duration_min + minutes > limit:
        raise ValidationError({'minutes': _("Dars ko'pi bilan %(n)s daqiqa davom etishi mumkin.") % {'n': limit}})
    old_end = lesson.starts_at + timedelta(minutes=lesson.duration_min)
    lesson.duration_min += minutes
    lesson.ending_warned_at = None
    lesson.save(update_fields=['duration_min', 'ending_warned_at'])
    moved = _shift_following_lessons(lesson, old_end=old_end, delta=timedelta(minutes=minutes))
    for item, old_start in moved:
        lesson_rescheduled(teacher=teacher, lesson=item, old_start=old_start, moved=[item], extended=True)
    audit.record(
        action='lesson.extend', actor=teacher, target=lesson, request=request,
        meta={'minutes': minutes, 'shifted': [str(item.pk) for item, _old in moved]},
    )
    return lesson, moved


def _shift_following_lessons(lesson: Lesson, *, old_end, delta) -> list:
    """O'qituvchining shu darsdan keyingi rejalashtirilgan darslari: oldingisi ustiga chiqib qolgani `delta` ga suriladi,
    u ham navbatdagisiga tegsa, zanjir davom etadi. Orada bo'sh vaqt yetsa to'xtaydi."""
    following = (
        Lesson.objects.select_for_update(of=('self',), no_key=True).select_related('course')
        .filter(
            course__teacher_id=lesson.course.teacher_id, course__is_active=True,
            status=Lesson.Status.SCHEDULED, starts_at__gte=old_end,
        )
        .order_by('starts_at')
    )
    moved, busy_until = [], old_end + delta
    for item in following:
        if item.starts_at >= busy_until:
            break
        old_start = item.starts_at
        item.starts_at = old_start + delta
        item.save(update_fields=['starts_at'])
        moved.append((item, old_start))
        busy_until = item.starts_at + timedelta(minutes=item.duration_min)
    return moved


def send_lesson_ending_reminders(*, now=None) -> int:
    """Tugashiga 10 daqiqa qolgan jonli darsning o'qituvchisidan davom ettirish-ettirmaslikni so'raydi (har davomiylikka
    bir marta). Har daqiqada `run_scheduler` chaqiradi."""
    from apps.notifications.services import send_event

    now = now or timezone.now()
    sent = 0
    waiting = Lesson.objects.filter(
        status=Lesson.Status.LIVE, ending_warned_at__isnull=True, course__is_active=True,
    ).select_related('course', 'course__teacher')
    for lesson in waiting:
        left = lesson.starts_at + timedelta(minutes=lesson.duration_min) - now
        if left > ENDING_WARNING_BEFORE:
            continue
        # avval belgilanadi: ikki jarayon bir paytda yurganda ham savol bitta bo'ladi
        if not Lesson.objects.filter(pk=lesson.pk, ending_warned_at__isnull=True).update(ending_warned_at=now):
            continue
        title = lesson.title or lesson.course.title
        if left > timedelta(0):
            text = lambda: _('«%(title)s» darsi tugashiga %(minutes)s daqiqa qoldi. Davom ettirasizmi?') % {'title': title, 'minutes': minutes_left(left)}
        else:
            text = lambda: _('«%(title)s» darsining rejadagi vaqti tugadi. Davom ettirasizmi?') % {'title': title}
        try:
            with transaction.atomic():
                send_event(
                    sender=lesson.course.teacher, recipients=[lesson.course.teacher], kind='lesson.ending_soon',
                    description=text, link_type='lesson', link_id=str(lesson.id),
                    data={
                        'lesson_id': str(lesson.id), 'course_id': str(lesson.course_id), 'duration_min': lesson.duration_min,
                        'ends_at': (lesson.starts_at + timedelta(minutes=lesson.duration_min)).isoformat(),
                        'extend_options': EXTEND_OPTIONS,
                    },
                )
            sent += 1
        except Exception:  # noqa: BLE001 — bitta buzuq dars qolganlarini to'xtatmasin
            logging.getLogger('apps').warning('lesson.ending_soon yuborilmadi (%s)', lesson.pk, exc_info=True)
    return sent


def auto_finish_expired_lessons(*, now=None) -> int:
    """HAQIQIY boshlangan vaqti (live_started_at + duration_min + 30 daqiqa
    grace) o'tib ketgan, lekin hali LIVE holatda qolib ketgan darslarni
    avtomatik yakunlaydi — o'qituvchi brauzeri yiqilib/ulanish uzilib,
    `lesson.finish` hech qachon chaqirilmagan holatlar uchun (masalan
    lesson-a9371dba4a2a kabi "stuck LIVE" darslar).

    DIQQAT (2026-09-04 tuzatildi): muddat REJALASHTIRILGAN `starts_at`dan
    emas, `live_started_at`dan hisoblanadi — o'qituvchi kech kirsa (masalan
    soat 15:00ga rejalashtirilgan, 15:45da kirgan), eski hisob-kitob darsni
    boshlangan zahoti "tugagan" deb topib, hali davom etayotgan safar
    o'rtada uzib qo'yardi (production'da kuzatilgan real bug).

    Davriy chaqirish uchun mo'ljallangan (management command + tashqi cron —
    loyihada Celery yo'q, xuddi send_deadline_reminders kabi). Video xonasi
    ham bir vaqtda o'chiriladi (apps.live.services.end_room) — faqat status
    emas, ishtirokchilar ham chiqarib yuboriladi.

    DIQQAT (2026-09-05 topilgan, production): `finish_lesson` o'zi yozuvni
    FINALIZE qilmaydi — bu odatda frontend'ning alohida
    `finalize_recording_video`/`finalize_recording_audio` so'rovlariga
    bog'liq, ular esa faqat o'qituvchi QO'LDA "Yakunlash"ni bosgan yo'ldan
    yuboriladi. O'qituvchi shu yerga — auto-finish yo'liga — tushib qolgan
    bo'lsa (frontend hech qachon "Yakunlash"ni chaqirmagan), o'sha
    so'rovlar HECH QACHON kelmaydi va yozuv abadiy "recording" holatida
    qotib qolardi, dars "finished" bo'lganidan keyin ham. Shuning uchun
    bu yerda `_ensure_recording_finalized` orqali mavjud bo'lgan
    bo'lak(lar) backend tomonidan o'zi finalize qilinadi.
    """
    now = now or timezone.now()
    finished = 0
    live_lessons = Lesson.objects.filter(status=Lesson.Status.LIVE).select_related('course', 'course__teacher')
    for lesson in live_lessons:
        if lesson.live_started_at:
            # Haqiqiy boshlangan vaqtdan hisoblanadi (o'qituvchi kech kirgan
            # bo'lishi mumkin) + 30 daqiqa "grace" — bu ish faqat chindan
            # OSILIB QOLGAN darslarni tozalash uchun, hali davom etayotgan
            # (rejalashtirilgandan uzoqroq cho'zilgan) darsni to'xtatmasin.
            ends_at = lesson.live_started_at + timedelta(minutes=lesson.duration_min + 30)
            if lesson.first_live_at:
                # Mutlaq chegara (2026-12-18): o'qituvchi qayta kirib `live_started_at`ni yangilayversa ham dars birinchi
                # boshlanganidan duration + 3 soatdan oshib "Dars ketmoqda" bo'lib qolmaydi.
                ends_at = min(ends_at, lesson.first_live_at + timedelta(minutes=lesson.duration_min + settings.LESSON_AUTO_FINISH_CAP_MIN))
        else:
            # Hech qachon jonli bo'lmagan (lekin nima uchundir LIVE holatda
            # qolib ketgan) eski yozuvlar uchun zaxira — eski xatti-harakat.
            ends_at = lesson.starts_at + timedelta(minutes=lesson.duration_min)
        if now < ends_at:
            continue
        try:
            # o'qituvchidan so'ralmagan: yozuv guruhga faqat oldindan "ha" tanlangan bo'lsa ketadi (aks holda Materiallarda qoladi)
            finish_lesson(teacher=lesson.course.teacher, lesson=lesson, post_recording=lesson.post_recording is True)
        except Exception:  # noqa: BLE001 — bitta buzuq dars qolganlarining yakunlanishini to'xtatmasin
            logging.getLogger('apps').exception('auto_finish_expired_lessons: finish failed (%s)', lesson.pk)
            continue
        try:
            _ensure_recording_finalized(lesson)
        except Exception:  # noqa: BLE001
            logging.getLogger('apps').exception('auto_finish_expired_lessons: recording finalize failed')
        try:
            from apps.live import services as live_services
            live_services.end_room(lesson)
        except Exception:  # noqa: BLE001
            logging.getLogger('apps').exception('auto_finish_expired_lessons: end_room failed')
        finished += 1
    return finished


def _can_see_lesson(user: User, lesson: Lesson) -> bool:
    return lessons_visible_to(user).filter(pk=lesson.pk).exists()


def lessons_visible_to(user: User):
    return selectors.lessons_for(user)


def set_lesson_reminder(*, user: User, lesson_id, minutes_before=None) -> ReminderPref:
    """"Eslatma qo'yish": shu dars boshlanishidan `minutes_before` (1-1440) daqiqa oldin shaxsiy bildirishnoma."""
    try:
        lesson = Lesson.objects.get(pk=lesson_id)
    except (Lesson.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Dars topilmadi.'))
    if not _can_see_lesson(user, lesson):
        raise NotFound(_('Dars topilmadi.'))
    if lesson.status != Lesson.Status.SCHEDULED:
        raise ValidationError({'detail': _("Faqat boshlanmagan darsga eslatma qo'yiladi.")})
    minutes = _reminder_minutes(minutes_before, user)
    pref, _created = ReminderPref.objects.update_or_create(
        user=user, kind=ReminderPref.Kind.LESSON, target_id=lesson.id, defaults={'minutes_before': minutes, 'sent_at': None},
    )
    return pref


def _reminder_minutes(value, user: User) -> int:
    if value in (None, ''):
        return user.lesson_reminder_minutes or 15
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        raise ValidationError({'minutes_before': _("Daqiqa son bo'lishi kerak.")})
    if not 1 <= minutes <= 1440:
        raise ValidationError({'minutes_before': _("1 dan 1440 gacha (24 soat).")})
    return minutes


def clear_reminder(*, user: User, kind: str, target_id) -> None:
    ReminderPref.objects.filter(user=user, kind=kind, target_id=target_id).delete()


def lesson_label(lesson: Lesson) -> str:
    """Dars nomi: mavzu bo'lsa o'zi, bo'lmasa "Guruh nomi · N-dars" (hamma mavzusiz dars bir xil kurs nomi bo'lib qolmasin)."""
    if lesson.title:
        return lesson.title
    number = Lesson.objects.filter(course_id=lesson.course_id, starts_at__lte=lesson.starts_at).exclude(
        status=Lesson.Status.CANCELLED).count()
    return f'{lesson.course.title} · {number}-dars' if number else lesson.course.title


def _may_still_be_reminded(pref: ReminderPref, target) -> bool:
    """Eslatma qo'yilgandan keyin guruhdan chiqqan (yoki guruhi arxivlangan) odamga yuborilmaydi."""
    if not target.course.is_active:
        return False
    if pref.kind == ReminderPref.Kind.LESSON:
        return _can_see_lesson(pref.user, target)
    from apps.exams.selectors import exams_for

    return exams_for(pref.user).filter(pk=target.pk).exists()


def send_personal_reminders(*, now=None) -> int:
    """Shaxsiy eslatmalar (dars va imtihon): vaqti kelganlarini yuboradi (bir marta — `sent_at`)."""
    from apps.exams.models import Exam
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    now = now or timezone.now()
    sent = 0
    due = ReminderPref.objects.filter(sent_at__isnull=True).select_related('user')
    for pref in due:
        if pref.kind == ReminderPref.Kind.LESSON:
            target = Lesson.objects.filter(pk=pref.target_id, status=Lesson.Status.SCHEDULED).select_related('course').first()
            title, link, kind = lesson_label(target) if target else '', 'lesson', 'lesson_reminder'
            sender = target.course.teacher if target else None
        else:
            target = Exam.objects.filter(pk=pref.target_id).select_related('course').first()
            title, link, kind = target.title if target else '', 'exam', 'exam_reminder'
            sender = target.course.teacher if target else None
        starts_at = target.starts_at if target else None
        if target is None or starts_at <= now or not _may_still_be_reminded(pref, target):
            ReminderPref.objects.filter(pk=pref.pk).delete()  # o'tib ketgan, bekor, o'chirilgan yoki guruhdan chiqqan
            continue
        if now < starts_at - timedelta(minutes=pref.minutes_before):
            continue
        try:
            send_notification(
                sender=sender,
                description=lambda: _('«%(title)s» %(minutes)s daqiqadan keyin boshlanadi (%(when)s).') % {'title': title, 'minutes': minutes_left(starts_at - now), 'when': timezone.localtime(starts_at).strftime('%d.%m.%Y %H:%M')},
                target_type=Notification.Target.USER, user_id=pref.user_id, kind=kind, link_type=link, link_id=str(pref.target_id),
            )
        except Exception:  # noqa: BLE001 — bitta xato qolgan eslatmalarni to'xtatmasin
            logging.getLogger('apps').exception('personal reminder failed (%s)', pref.pk)
            continue
        ReminderPref.objects.filter(pk=pref.pk).update(sent_at=now)
        sent += 1
    return sent


def send_lesson_reminders(*, now=None) -> int:
    """"Dars N daqiqadan keyin boshlanadi" bildirishnomasi — o'qituvchi va
    kursga APPROVED yozilgan har bir o'quvchi uchun, har biri o'zining
    `User.lesson_reminder_minutes` sozlamasiga ko'ra (standart — 15 daqiqa).

    Davriy chaqirish uchun (management command + tashqi cron, har daqiqada —
    boshqa davriy vazifalardan farqli, bu yerda vaqt aniqligi muhim, 10
    daqiqalik oraliq eslatmani 5-15 daqiqa orasida noaniq qilib qo'yardi).
    Har (dars, foydalanuvchi) juftligiga faqat bir marta — `LessonReminder`
    bilan belgilanadi.
    """
    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    now = now or timezone.now()
    # Sozlama foydalanuvchiga xos bo'lgani uchun, oldindan "qancha vaqt oldin"
    # ekanini bilmaymiz — oqilona yuqori chegara (eng uzoq real sozlamani
    # ham qamrab oladi), har juftlik uchun aniq chegara alohida tekshiriladi.
    upper_bound = now + timedelta(hours=24)
    lessons = (
        Lesson.objects.filter(
            status=Lesson.Status.SCHEDULED, starts_at__gt=now, starts_at__lte=upper_bound, course__is_active=True,
        )
        .select_related('course', 'course__teacher')
    )
    sent = 0
    lessons = list(lessons)
    lesson_ids = [lesson.id for lesson in lessons]
    personal = set(ReminderPref.objects.filter(
        kind=ReminderPref.Kind.LESSON, target_id__in=lesson_ids,
    ).values_list('target_id', 'user_id'))
    # Har daqiqada ishlaydi: o'quvchilar va yuborilganlar bitta-bitta so'rov bilan oldindan (dars x o'quvchi so'rovlari o'rniga)
    reminded = set(LessonReminder.objects.filter(lesson_id__in=lesson_ids).values_list('lesson_id', 'user_id'))
    students = {}
    for enrollment in Enrollment.objects.filter(
        course_id__in={lesson.course_id for lesson in lessons}, status=Enrollment.Status.APPROVED,
    ).select_related('student'):
        students.setdefault(enrollment.course_id, []).append(enrollment.student)
    for lesson in lessons:
        participants = [lesson.course.teacher] + students.get(lesson.course_id, [])
        for user in participants:
            if (lesson.id, user.id) in personal:
                continue  # shaxsiy eslatma shu dars uchun umumiy sozlamani almashtiradi (pastda yuboriladi)
            remind_at = lesson.starts_at - timedelta(minutes=user.lesson_reminder_minutes)
            if now < remind_at or (lesson.id, user.id) in reminded:
                continue
            try:
                send_notification(
                    sender=lesson.course.teacher,
                    description=(
                        lambda: _('«%(title)s» darsi %(minutes)s daqiqadan keyin boshlanadi (%(when)s).') % {'title': lesson.title or lesson.course.title, 'minutes': minutes_left(lesson.starts_at - now),
                        'when': timezone.localtime(lesson.starts_at).strftime('%d.%m.%Y %H:%M')}
                    ),
                    target_type=Notification.Target.USER, user_id=user.id,
                    kind='lesson_reminder', link_type='lesson', link_id=str(lesson.id),
                )
                LessonReminder.objects.create(lesson=lesson, user=user)
            except Exception:  # noqa: BLE001
                logging.getLogger('apps').exception('lesson reminder failed (%s/%s)', lesson.pk, user.pk)
                continue
            sent += 1
    return sent + send_personal_reminders(now=now)


def _ensure_recording_finalized(lesson: Lesson) -> None:
    """`auto_finish_expired_lessons` darsni majburan yakunlaganda chaqiriladi.

    Oddiy yo'lda (o'qituvchi qo'lda "Yakunlash"ni bosganda) frontend
    darsni tugatgandan keyin ikkita alohida so'rov yuboradi:
    `finalize_recording_video` va `finalize_recording_audio`. Shu yerga —
    auto-finish yo'liga — tushgan darsda bu so'rovlar HECH QACHON
    kelmaydi (frontend bu holatdan bexabar), shuning uchun mavjud bo'lgan
    video/audio bo'lak(lar)ini backend o'zi "tayyor" deb belgilaydi va
    birlashtirishni (yoki bitta tomon bilan yakunlashni) ishga tushiradi —
    frontend signaliga umuman bog'liq qolmasdan."""
    from django.conf import settings

    from apps.live import services as live_services

    from .models import LessonRecording

    recording = LessonRecording.objects.filter(lesson=lesson).first()
    if recording is None:
        return
    if recording.video_file_name and not recording.video_ready_at:
        recording.video_ready_at = timezone.now()
        recording.save(update_fields=['video_ready_at', 'updated_at'])
    if recording.audio_file_name and not recording.audio_finalized_at:
        recording.audio_finalized_at = timezone.now()
        recording.save(update_fields=['audio_finalized_at', 'updated_at'])
    if not settings.RECORDINGS_LOCAL:
        return  # fayllar boshqa serverda — birlashtirishni o'sha yerdagi `recover_recordings` bajaradi
    live_services.maybe_start_merge(lesson.id)
    live_services.finalize_single_side(lesson.id)


LATE_AFTER_MINUTES = 5      # darsning haqiqiy boshlanishidan shuncha o'tib kirsa — "kechikdi"
ABSENT_AFTER_MINUTES = 10   # jonli dars boshlanib shuncha o'tsa va o'quvchi kirmagan bo'lsa — "kelmadi"


@transaction.atomic
def mark_joined(*, lesson: Lesson, student: User) -> Attendance:
    attendance, _created = Attendance.objects.get_or_create(lesson=lesson, student=student)
    if attendance.joined_at is None:
        joined_at = timezone.now()
        # shartli yozuv: ikki qurilma bir paytda kirsa ham ota-onaga "darsga kirdi" bir marta ketadi
        if Attendance.objects.filter(pk=attendance.pk, joined_at__isnull=True).update(joined_at=joined_at):
            attendance.joined_at = joined_at
            transaction.on_commit(lambda: notify_parents_attendance(lesson=lesson, student=student, at=joined_at))
        else:
            attendance.refresh_from_db(fields=['joined_at'])
    elif attendance.left_at is not None and mark_rejoined(lesson=lesson, student=student):
        attendance.left_at = None
    return attendance


def mark_rejoined(*, lesson: Lesson, student: User, left_before=None) -> bool:
    """Chiqib ketgan o'quvchi jonli darsga qaytdi: `left_at` tozalanadi va davomat OXIRGI chiqishgacha sanaladi (aks holda
    qaytib dars oxirigacha o'tirgan o'quvchi "22 daqiqa, chiqdi" bo'lib qolardi). `left_before` — shundan keyin yozilgan
    chiqish tegilmaydi (chiqayotib yo'lda qolgan so'rov uni bekor qilmasin)."""
    rows = Attendance.objects.filter(
        lesson=lesson, student=student, left_at__isnull=False, lesson__status=Lesson.Status.LIVE)
    if left_before is not None:
        rows = rows.filter(left_at__lt=left_before)
    return bool(rows.update(left_at=None))


def _attendance_recipients(student: User, *, absence_like: bool) -> list:
    """Farzandning tasdiqlangan ota-onalari. `analytics` roziligi o'chiq bo'lsa davomat xabari yuborilmaydi; `absence_like`
    (kechikdi/kelmadi) uchun ota-ona `notify_child_absent` ni o'chirib qo'ygan bo'lsa ham."""
    from apps.accounts import consent
    from apps.accounts.models import ParentChildLink

    if consent.is_denied(student, 'analytics'):
        return []
    parents = User.objects.filter(
        is_active=True, child_links__student=student, child_links__status=ParentChildLink.Status.APPROVED)
    if absence_like:
        parents = parents.filter(notify_child_absent=True)
    return list(parents.distinct())


def _attendance_event(*, lesson: Lesson, student: User, kind: str, text: str, data: dict) -> bool:
    from apps.accounts.services import _display_name
    from apps.notifications import services as notification_services

    recipients = _attendance_recipients(student, absence_like=kind in ('attendance.late', 'attendance.missed'))
    if not recipients:
        return False
    try:
        notification = notification_services.send_event(
            sender=student, recipients=recipients, kind=kind, link_type='lesson', link_id=str(lesson.pk),
            description=text,
            data={'student_id': str(student.pk), 'lesson_id': str(lesson.pk), 'course_id': str(lesson.course_id),
                  'course_title': lesson.course.title, 'name': _display_name(student), **data},
        )
        return notification is not None
    except Exception:  # noqa: BLE001 — bildirishnoma xatosi davomatni to'xtatmasin
        import logging

        logging.getLogger('apps').exception('%s bildirishnomasi yuborilmadi', kind)
        return False


def notify_parents_attendance(*, lesson: Lesson, student: User, at) -> None:
    """Farzand darsga birinchi marta kirganda ota-onalarga: `attendance.joined`, yoki dars haqiqiy boshlanishidan
    LATE_AFTER_MINUTES dan keyin kirgan bo'lsa `attendance.late`."""
    from apps.accounts.services import _display_name

    late_minutes = int((at - lesson.began_at).total_seconds() // 60) if lesson.live_started_at else 0
    clock = timezone.localtime(at).strftime('%d.%m.%Y %H:%M')  # 2026-11-10: sana ham (avval faqat soat edi)
    name, course = _display_name(student), lesson.course.title
    if late_minutes > LATE_AFTER_MINUTES:
        _attendance_event(
            lesson=lesson, student=student, kind='attendance.late', data={'joined_at': at.isoformat(), 'late_minutes': late_minutes},
            text=lambda: _("%(name)s darsga %(minutes)s daqiqa kechikdi · %(course)s · %(clock)s da qo'shildi") % {'name': name, 'minutes': late_minutes, 'course': course, 'clock': clock},
        )
    else:
        _attendance_event(
            lesson=lesson, student=student, kind='attendance.joined', data={'joined_at': at.isoformat()},
            text=lambda: _("%(name)s darsga kirdi · %(course)s · %(clock)s da qo'shildi") % {'name': name, 'course': course, 'clock': clock},
        )


@transaction.atomic
def notify_absent_students(lesson: Lesson) -> int:
    """Dars bo'yicha hali kirmagan (tasdiqlangan yozilgan) o'quvchilarning ota-onalariga `attendance.missed` — har o'quvchi
    uchun faqat BIR marta (qayta chaqirilsa takrorlanmaydi). Guruhga dars boshlangandan keyin qabul qilingan o'quvchi bu darsga
    "kelmadi" emas (davomat hisobi bilan bir xil qoida). Qaytaradi: nechta o'quvchi uchun yuborildi."""
    from apps.accounts.services import _display_name
    from apps.notifications.models import Notification

    # dars qatori qulflanadi: cron va "darsni yakunlash" bir paytda kelsa ota-onaga ikkita xabar ketmasin
    Lesson.all_objects.select_for_update(no_key=True).values_list('pk', flat=True).filter(pk=lesson.pk).first()
    joined = Attendance.objects.filter(lesson=lesson, joined_at__isnull=False).values('student_id')
    members = Enrollment.objects.filter(selectors.joined_by(lesson.began_at), course=lesson.course, status=Enrollment.Status.APPROVED)
    absent = User.objects.filter(pk__in=members.values('student_id')).exclude(pk__in=joined)
    # allaqachon xabar berilganlar bitta so'rov bilan (har o'quvchi uchun JSON maydon bo'yicha qidiruv o'rniga)
    notified = {
        str((data or {}).get('student_id')) for data in Notification.objects.filter(
            kind='attendance.missed', link_type='lesson', link_id=str(lesson.pk),
        ).values_list('data', flat=True)
    }
    sent = 0
    for student in absent:
        if str(student.pk) in notified:
            continue
        sent += _attendance_event(
            lesson=lesson, student=student, kind='attendance.missed', data={},
            text=lambda: _('%(name)s darsga kelmadi · %(course)s') % {'name': _display_name(student), 'course': lesson.course.title},
        )
    return sent


def send_absence_alerts(*, now=None) -> int:
    """Jonli dars boshlanib ABSENT_AFTER_MINUTES o'tgan, hali davom etayotgan darslar bo'yicha kelmaganlar haqida ota-onaga xabar
    (rejalashtiruvchi har daqiqada). Qaytaradi: yuborilgan xabarlar soni."""
    now = now or timezone.now()
    lessons = Lesson.objects.annotate(_began=selectors.began_at_expr()).filter(
        status=Lesson.Status.LIVE, live_started_at__isnull=False, course__is_active=True,
        _began__lte=now - timedelta(minutes=ABSENT_AFTER_MINUTES), _began__gte=now - timedelta(hours=6),
    ).select_related('course')
    return sum(notify_absent_students(lesson) for lesson in lessons)


@transaction.atomic
def mark_left(*, lesson_id, student: User) -> bool:
    updated = Attendance.objects.filter(
        lesson_id=lesson_id, student=student, left_at__isnull=True
    ).update(left_at=timezone.now())
    return bool(updated)


# ── Dars video yozuvi: ko'rish/oqim/o'chirish (faqat platforma ichida) ──────
# EduTech.docx: yozuv faqat platformada ochiladi — yuklab olib bo'lmaydi.
# Himoya: auth bilan beriladigan MUDDATLI imzolangan stream havolasi (3 soat),
# Content-Disposition: inline (pleer ochadi, "saqlash" taklif qilinmaydi),
# doimiy/ochiq URL yo'q.

RECORDING_STREAM_MAX_AGE = 3 * 60 * 60  # imzolangan havola muddati (sekund)


def _can_view_lesson(user: User, lesson: Lesson) -> bool:
    if lesson.course.teacher_id == user.id:
        return True
    if Enrollment.objects.filter(
        course=lesson.course, student=user, status=Enrollment.Status.APPROVED,
    ).exists():
        return True
    from apps.accounts.models import ParentChildLink
    child_ids = ParentChildLink.objects.filter(
        parent=user, status=ParentChildLink.Status.APPROVED,
    ).values_list('student_id', flat=True)
    return Enrollment.objects.filter(
        course=lesson.course, student_id__in=child_ids,
        status=Enrollment.Status.APPROVED,
    ).exists()


def _recording_path(recording):
    """Ijro etiladigan fayl: tayyor MP4 nusxa bo'lsa — shu (asl WebM `prune_recordings` bilan o'chirilgan bo'lishi mumkin),
    aks holda asl fayl."""
    from django.conf import settings
    if recording.mp4_file_name:
        mp4_path = settings.RECORDINGS_DIR / recording.mp4_file_name
        if mp4_path.exists():
            return mp4_path
    return settings.RECORDINGS_DIR / recording.file_name


def remove_recording_files(recording) -> None:
    """Yozuvning BARCHA fayllarini (yakuniy WebM, MP4/M4A nusxa, xom video va audio qismlar) diskdan o'chiradi."""
    from django.conf import settings
    for name in (recording.file_name, recording.mp4_file_name, recording.video_file_name, recording.audio_file_name):
        if name:
            (settings.RECORDINGS_DIR / name).unlink(missing_ok=True)


def _egress_waiting(recording) -> bool:
    from apps.live import egress
    return egress.waiting(recording)


def _one_side_stale(recording, *, wait=timedelta(minutes=2)) -> bool:
    """Video YOKI audiodan bittasi tayyor, ikkinchisi belgilangan vaqtdan
    beri kelmagan bo'lsa — True (finalize_single_side chaqirilishi kerak).
    Ikkalasi ham hali yo'q, yoki ikkalasi ham tayyor bo'lsa — False
    (bu holatlar boshqa yo'l bilan hal qilinadi)."""
    if recording.video_ready_at and not recording.audio_finalized_at:
        return timezone.now() - recording.video_ready_at > wait
    if recording.audio_finalized_at and not recording.video_ready_at:
        return timezone.now() - recording.audio_finalized_at > wait
    return False


def _recording_stats(lesson: Lesson) -> dict:
    """Dars yozuvi ekranidagi kartalar: ishtirokchilar (qatnashgan o'quvchilar), davomat foizi, doska sahifalari."""
    attended = Attendance.objects.filter(lesson=lesson, joined_at__isnull=False).count()
    # foiz dars kartasi va tahlil bilan bir xil tarkibdan: keyin qo'shilgan va guruhdan chiqqanlar sanalmaydi
    row = selectors.with_attended_members(
        selectors.with_enrolled_at_lesson(Lesson.objects.filter(pk=lesson.pk), 'enrolled'), 'members_attended').get()
    pages = sum(1 for sheet in lesson.board_sheets.all() if sheet.strokes)
    return {
        'participants_count': attended,
        'attendance_rate': round(row.members_attended * 100 / row.enrolled) if row.enrolled else 0,
        'board_pages': pages,
    }


def _board_extras(lesson: Lesson, recording) -> dict:
    """Yozuv sahifasi uchun doska ma'lumotlari: `chapters` (doska sahifasi almashgan vaqtlar), `board_page_previews`
    (sahifalarning kichik rasmlari — imzolangan muddatli havola), `pdf_url` (bo'sh bo'lmasa)."""
    from django.core import signing

    sheets = [s for s in lesson.board_sheets.order_by('index') if s.strokes]
    if not sheets:
        return {'chapters': [], 'board_page_previews': [], 'pdf_url': None}
    started = recording.video_started_at or recording.audio_started_at or lesson.live_started_at or recording.created_at
    token = signing.TimestampSigner(salt='board-preview').sign(str(lesson.id))
    chapters, previews = [], []
    for position, sheet in enumerate(sheets):
        seconds = 0 if position == 0 else max(0, int((sheet.created_at - started).total_seconds()))
        chapters.append({'seconds': seconds, 'title': sheet.title or f'Doska {sheet.index + 1}'})
        previews.append({
            'page': sheet.index + 1, 'title': sheet.title,
            'image_url': f'/api/v1/lessons/{lesson.id}/board/preview/{sheet.index}/?t={token}',
        })
    return {'chapters': chapters, 'board_page_previews': previews, 'pdf_url': f'/api/v1/board/{lesson.id}/pdf/'}


def board_preview_png(*, lesson: Lesson, index: int, token: str) -> bytes:
    """Imzolangan token bilan doska sahifasining PNG rasmi (kengligi 640 px)."""
    import io

    from django.core import signing

    from apps.board.render import render_sheet

    try:
        value = signing.TimestampSigner(salt='board-preview').unsign(token, max_age=RECORDING_STREAM_MAX_AGE)
    except signing.BadSignature:
        raise PermissionDenied(_('Havola yaroqsiz yoki muddati tugagan.'))
    if value != str(lesson.id):
        raise PermissionDenied(_('Havola boshqa darsga tegishli.'))
    sheet = lesson.board_sheets.filter(index=index).first()
    if sheet is None or not sheet.strokes:
        raise NotFound(_('Sahifa topilmadi.'))
    image = render_sheet(sheet.strokes).convert('RGB')
    image.thumbnail((640, 360))
    buffer = io.BytesIO()
    image.save(buffer, format='PNG', optimize=True)
    return buffer.getvalue()


def lesson_conflicts(*, teacher: User, start, duration, exclude=None) -> dict:
    """O'qituvchining berilgan vaqt oralig'iga (`start` dan `duration` daqiqa) to'g'ri keladigan boshqa darslari.
    Bekor qilingan/tugagan darslar hisobga olinmaydi."""
    from datetime import timedelta

    from apps.core.limits import check_ahead

    moment = check_ahead(parse_moment(start, 'start'), 'start')
    if moment is None:
        raise ValidationError({'start': _("Noto'g'ri vaqt (ISO ko'rinishida bo'lishi kerak).")})
    try:
        minutes = int(duration if duration not in (None, '') else 45)
    except (TypeError, ValueError):
        raise ValidationError({'duration': _("Butun son bo'lishi kerak.")}) from None
    if not 1 <= minutes <= 24 * 60:
        raise ValidationError({'duration': _("1 dan 1440 daqiqagacha bo'lishi kerak.")})
    end = moment + timedelta(minutes=minutes)
    # Dars davomiyligi bazada daqiqa (butun son) — kesishishni Python'da tekshiramiz; bazadan faqat mumkin bo'lgan
    # oynadagilar olinadi (bir dars sutkadan uzoq bo'lmaydi)
    rows = Lesson.objects.filter(
        course__teacher=teacher, status__in=(Lesson.Status.SCHEDULED, Lesson.Status.LIVE),
        starts_at__lt=end, starts_at__gt=moment - timedelta(days=1),
    ).select_related('course')
    if exclude:
        rows = rows.exclude(pk=exclude) if _is_uuid_text(exclude) else rows
    lessons = [
        {'id': str(row.id), 'title': row.title, 'course': str(row.course_id), 'course_title': row.course.title,
         'starts_at': row.starts_at, 'duration_min': row.duration_min}
        for row in rows.order_by('starts_at') if row.starts_at + timedelta(minutes=row.duration_min) > moment
    ]
    return {'has_conflict': bool(lessons), 'lessons': lessons}


def _is_uuid_text(value) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


@transaction.atomic
def share_recording(*, teacher: User, lesson: Lesson):
    """Tayyor dars yozuvini guruh chatiga yuboradi. Qaytaradi: chat xabari. Yozuv guruhda allaqachon bo'lsa (avtomatik yoki
    qo'lda yuborilgan, o'chirilmagan) yangi xabar yaratilmaydi — o'sha xabar qaytadi (2026-12-19)."""
    from apps.chat.models import Message

    from .models import LessonRecording

    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi yozuvni chatga yuboradi."))
    recording = LessonRecording.objects.select_for_update().filter(lesson=lesson).first()
    from . import transcode

    if recording is None or recording.status != LessonRecording.Status.COMPLETED or transcode.is_converting(recording):
        raise ValidationError({'detail': _("Yozuv hali tayyor emas.")})
    sent = Message.objects.filter(
        room__course=lesson.course, system_key='recording_ready', system_params__lesson_id=str(lesson.id), deleted_at__isnull=True,
    ).order_by('-created_at').first()
    if sent is not None:
        return sent
    if recording.announced_at is None:  # avtomatik e'lon ham ikkinchi xabar yubormasin
        recording.announced_at, recording.announce_failed_at = timezone.now(), None
        recording.save(update_fields=['announced_at', 'announce_failed_at', 'updated_at'])
    return publish_recording_message(lesson, recording.title or lesson.title or lesson.course.title)


def _missing_chunks(recording) -> dict:
    """Serverga yetib kelmagan bo'laklar soni (`_append_chunk` sessiya yozuvlariga qo'shib boradi). Sessiya oxiridagi
    yo'qolgan bo'laklar (ulardan keyin hech narsa kelmagan) bu yerda ko'rinmaydi."""
    return {
        kind: sum(s.get('missing', 0) for s in getattr(recording, f'{kind}_sessions') or [] if isinstance(s, dict))
        for kind in ('video', 'audio')
    }


def _recording_incomplete(recording) -> bool:
    """Yozuvning bir qismi serverga yetmagan yoki yakuniy fayl yig'ilgandan keyin kelgan — mijoz buni aytishi kerak."""
    if any(_missing_chunks(recording).values()):
        return True
    return LATE_CHUNK_WARNING.split('%s')[0] in (recording.merge_warning or '')


def recording_display_status(recording, lesson: Lesson) -> str:
    """Mijozga ko'rinadigan holat. Dars tugagan, server yozuvi esa hali yakunlanmagan bo'lsa "yozilmoqda" emas, "tayyorlanmoqda"."""
    from . import transcode
    from .models import LessonRecording

    if recording.status == LessonRecording.Status.COMPLETED and transcode.is_converting(recording):
        return 'converting'
    if lesson.status == Lesson.Status.FINISHED and recording.status == LessonRecording.Status.RECORDING and _egress_waiting(recording):
        return LessonRecording.Status.MERGING.value
    return recording.status


def recording_info(*, user: User, lesson: Lesson) -> dict:
    """Yozuv holati + tayyor bo'lsa muddatli stream havolasi."""
    from django.core import signing

    from .models import LessonRecording

    if not _can_view_lesson(user, lesson):
        raise PermissionDenied(_("Bu dars yozuvini ko'rish huquqingiz yo'q."))
    recording = LessonRecording.objects.filter(lesson=lesson).first()
    if recording is None:
        raise NotFound(_("Bu darsda video yozuv yo'q."))

    from datetime import timedelta

    # Fayl diskka tushgan bo'lsa — tayyor deb belgilaymiz
    path = _recording_path(recording) if recording.file_name else None
    file_ready = bool(path and path.exists() and path.stat().st_size > 0)
    in_progress = recording.status in (
        LessonRecording.Status.PENDING, LessonRecording.Status.RECORDING,
        LessonRecording.Status.MERGING,
    )
    if file_ready and in_progress and lesson.status == Lesson.Status.FINISHED:
        recording.status = LessonRecording.Status.COMPLETED
        recording.save(update_fields=['status', 'updated_at'])
    elif (
        in_progress and lesson.status == Lesson.Status.FINISHED and not file_ready
        and _one_side_stale(recording) and not _egress_waiting(recording)
    ):
        # Video YOKI audiodan faqat bittasi keldi, ikkinchisi 2 daqiqadan
        # beri kelmadi (masalan o'qituvchi brauzeri yopilib qoldi) —
        # butun yozuvni yo'qotmaslik uchun MAVJUD tomon bilan yakunlaymiz.
        from apps.live import services as live_services
        live_services.finalize_single_side(lesson.id)
        recording.refresh_from_db()
        path = _recording_path(recording) if recording.file_name else None
        file_ready = bool(path and path.exists() and path.stat().st_size > 0)
    elif in_progress and lesson.status == Lesson.Status.FINISHED and not file_ready and not _egress_waiting(recording):
        # Dars tugagan, video ham hali boshlanmagan/tayyor emas — yozuv
        # chiqmagan (masalan, xonada media bo'lmagan). Abadiy "yozilmoqda"
        # qolib ketmasin — halol failed holatiga o'tkazamiz.
        # Birlashtirish esa uzun darsda bir necha daqiqa oladi: u faqat `MERGE_STUCK_AFTER` dan keyin o'lgan hisoblanadi.
        from apps.live.services import MERGE_STUCK_AFTER
        merging = recording.status == LessonRecording.Status.MERGING
        reference = recording.updated_at if merging else recording.ended_at or recording.updated_at
        if reference and timezone.now() - reference > (MERGE_STUCK_AFTER if merging else timedelta(minutes=3)):
            seen = recording.status
            recording.status = LessonRecording.Status.FAILED
            if recording.egress_files and not (recording.video_file_name or recording.audio_file_name):
                recording.error = "Dars yozilmadi: server yozuvi fayl bermadi. Administratorga xabar bering."
            elif not (recording.video_file_name or recording.audio_file_name):
                # Serverga bitta ham bo'lak kelmagan: yozuv brauzerda boshlanmagan (o'qituvchi "Darsni yozib olish" oynasida
                # "Keyinroq"ni bosgan yoki ekranni ulashmagan) yoki brauzer bo'laklarni yubora olmagan
                recording.error = (
                    "Yozuv fayli yaratilmadi: serverga bo'laklar kelmadi — o'qituvchi darsda ekranni ulashmagan (yozuv boshlanmagan) "
                    "yoki brauzer bo'laklarni yubora olmagan."
                )
            else:
                recording.error = (
                    "Yozuv bo'laklari keldi, lekin yakuniy fayl yig'ilmadi — yozuv avtomatik qayta tiklanadi."
                )
            # Shu orada birlashtirish tugagan bo'lsa uning natijasi ustidan yozilmaydi
            LessonRecording.objects.filter(pk=recording.pk, status=seen).update(
                status=recording.status, error=recording.error, updated_at=timezone.now(),
            )
            recording.refresh_from_db()

    from . import transcode

    # MP4 nusxa tayyor bo'lguncha yangi yozuv hech kimga (o'qituvchiga ham) ochilmaydi: `status: "converting"`, `stream_url: null`.
    # Konvertatsiya xato bilan tugasa yoki juda cho'zilsa — asl WebM bilan ochiladi.
    converting = file_ready and recording.status == LessonRecording.Status.COMPLETED and transcode.is_converting(recording)
    data = {
        'lesson_id': str(lesson.id),
        'title': recording.title or lesson.title or lesson.course.title,
        'status': 'converting' if converting else recording_display_status(recording, lesson),
        'ready': file_ready and not converting,
        'post_to_chat': recording.post_to_chat,
        'incomplete': _recording_incomplete(recording),
        'missing_chunks': _missing_chunks(recording),
        'created_at': recording.created_at,
        'ended_at': recording.ended_at,
        'error': recording.error,
        'stream_url': None,
        'thumbnail_url': None,
        **_recording_stats(lesson),
        **_board_extras(lesson, recording),
    }
    previews = data.get('board_page_previews') or []
    data['thumbnail_url'] = previews[0].get('image_url') if previews else None  # video muqovasi: doskaning birinchi sahifasi
    if file_ready and not converting:
        # Imzolangan, muddatli havola — <video src> uchun (headerlarsiz),
        # 3 soatdan keyin yaroqsiz. Foydalanuvchi tekshiruvi SHU yerda bo'ldi.
        token = signing.TimestampSigner(salt='recording-stream').sign(str(lesson.id))
        data['stream_url'] = f'/api/v1/lessons/{lesson.id}/recording/stream/?t={token}'
    return data


def recording_stream_path(*, lesson: Lesson, token: str):
    """Imzolangan tokenni tekshirib fayl yo'lini qaytaradi (stream view uchun)."""
    from django.core import signing

    from .models import LessonRecording

    try:
        value = signing.TimestampSigner(salt='recording-stream').unsign(token, max_age=RECORDING_STREAM_MAX_AGE)
    except signing.BadSignature:
        raise PermissionDenied(_('Havola yaroqsiz yoki muddati tugagan.'))
    if value != str(lesson.id):
        raise PermissionDenied(_('Havola boshqa darsga tegishli.'))
    recording = LessonRecording.objects.filter(lesson=lesson).first()
    if recording is None or not recording.file_name:
        raise NotFound(_("Yozuv topilmadi."))
    from . import transcode

    if transcode.is_converting(recording):
        raise NotFound(_("Yozuv hali tayyor emas."))
    path = _recording_path(recording)  # iOS ham ochadigan MP4 nusxa tayyor bo'lsa — shu (WebM iOS'da ochilmaydi)
    if not path.exists():
        raise NotFound(_("Yozuv fayli hali tayyor emas."))
    return path


@transaction.atomic
def delete_recording(*, teacher: User, lesson: Lesson) -> None:
    """Faqat kurs o'qituvchisi. Fayllar (yakuniy + xom video/audio) ham,
    yozuv ham o'chadi."""

    from .models import LessonRecording

    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Yozuvni faqat kurs o'qituvchisi o'chira oladi."))
    recording = LessonRecording.objects.filter(lesson=lesson).first()
    if recording is None:
        raise NotFound(_("Yozuv yo'q."))
    audit.record(action='recording.delete', actor=teacher, target=lesson, meta={'recording': str(recording.pk)})
    transaction.on_commit(lambda: remove_recording_files(recording), robust=True)
    recording.delete()


# ── Dars video+audio yozuvi — o'qituvchi brauzeridan chunked upload ────────
# EduTech optimallashtirish (2026-08-28, 2-bosqich): ikkalasi HAM
# o'qituvchi brauzeridan keladi — video `getDisplayMedia` orqali ekranning
# o'zi ("print screen" kabi — kim gapirsa, kim ekran ulashsa, kim
# kamerasini yoqsa, hammasi tabiiy ko'rinadi), audio esa Web Audio API
# orqali barcha ishtirokchilar ovozi ichkarida aralashtiriladi. Ikkalasi
# ham bo'lak-bo'lak (30-60s) yuboriladi — server deyarli CPU sarflamaydi
# (faqat diskka yozish). Ikkalasi tayyor bo'lgach
# `apps.live.services.maybe_start_merge` fon jarayonida ffmpeg bilan
# birlashtiradi; faqat bittasi kelsa (ikkinchisi hech qachon kelmasa),
# `finalize_single_side` mavjud bo'lgani bilan yakunlaydi.

AUDIO_CHUNK_MAX_MB = 10  # 30-60s audio uchun me'yordan ancha katta — xato/suiiste'moldan himoya
VIDEO_CHUNK_MAX_MB = 50  # 30-60s ekran video uchun me'yordan ancha katta
# Kvota (2026-12-06 audit): bitta dars xom faylining eng katta hajmi = daqiqasiga MB x max(rejadagi davomiylik x 2, 120 daqiqa);
# tugagan darsga bo'lak faqat fayl oxirgi marta yozilganidan LATE_CHUNK_GRACE soniya ichida; diskda RECORDING_MIN_FREE_MB qolishi shart
RECORDING_MB_PER_MINUTE = {'audio': 2, 'video': 40}
LATE_CHUNK_GRACE = 2 * 3600


class InsufficientStorage(APIException):
    status_code = 507
    default_code = 'insufficient_storage'
    default_detail = _("Serverda yozuv uchun joy qolmadi. Administratorga xabar bering.")


def _check_chunk_quota(*, kind: str, lesson: Lesson, path, incoming: int) -> None:
    import shutil
    import time

    from django.conf import settings

    if lesson.status in (Lesson.Status.SCHEDULED, Lesson.Status.CANCELLED):
        raise ValidationError({'detail': _("Dars jonli emas: yozuv qabul qilinmaydi.")})
    size = path.stat().st_size if path.exists() else 0
    if path.exists():
        last_write = path.stat().st_mtime
    else:
        last_write = ((lesson.live_started_at or lesson.starts_at) + timedelta(minutes=lesson.duration_min or 45)).timestamp()
    if lesson.status == Lesson.Status.FINISHED and time.time() - last_write > LATE_CHUNK_GRACE:
        raise ValidationError({'detail': _("Dars allaqachon tugagan: yozuv qabul qilinmaydi.")})
    minutes = max((lesson.duration_min or 45) * 2, 120)
    if size + incoming > RECORDING_MB_PER_MINUTE[kind] * minutes * 1024 * 1024:
        raise ValidationError({'detail': _("Dars yozuvi uchun hajm chegarasi tugadi.")})
    min_free = int(getattr(settings, 'RECORDING_MIN_FREE_MB', 2048) or 0) * 1024 * 1024
    try:
        free = shutil.disk_usage(settings.RECORDINGS_DIR).free
    except OSError:
        return
    if min_free and free - incoming < min_free:
        logging.getLogger('apps').error('recording: diskda joy qolmadi (%s MB)', free // (1024 * 1024))
        raise InsufficientStorage()


LATE_CHUNK_WARNING = "Yakunlash boshlangandan keyin %s bo'lagi keldi, yakuniy faylga kirmagan bo'lishi mumkin"


def _append_chunk(*, kind: str, teacher: User, lesson: Lesson, chunk, started_at, session, index) -> bool:
    """Audio/video bo'lagini yozuv fayliga qo'shib boradi. `kind` — 'audio' | 'video'.

    Takror yuborishdan himoya: brauzer `session` (yozuv sessiyasi id'si) va `index` (shu sessiyadagi 0 dan boshlanuvchi
    tartib raqami) yuborsa, allaqachon yozilgan raqam (`index < kutilgan`) qayta YOZILMAYDI — javob yo'qolib qayta
    yuborilgan bo'lak faylni buzmaydi. Yangi `session` (sahifa qayta ochilgan, yozuv qayta boshlangan) — yangi hisob.
    Ikkalasi ham berilmasa (eski mijoz) — avvalgidek shunchaki qo'shiladi. Qator qulflanadi: bir vaqtda kelgan ikki so'rov
    fayl ichida aralashib ketmaydi. Qaytaradi: bo'lak yozildimi (False — takror edi)."""
    from django.conf import settings
    from django.db import transaction

    from .models import LessonRecording

    label = {'audio': 'audio', 'video': 'video'}[kind]
    max_mb = AUDIO_CHUNK_MAX_MB if kind == 'audio' else VIDEO_CHUNK_MAX_MB
    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi %(what)s yuklashi mumkin.") % {'what': label})
    if chunk.size > max_mb * 1024 * 1024:
        raise ValidationError({'chunk': _("Bo'lak %(max_mb)s MB dan katta.") % {'max_mb': max_mb}})
    session = clean_text(session, 'session')[:64]
    if index is not None:
        try:
            index = int(index)
        except (TypeError, ValueError):
            raise ValidationError({'index': _("Butun son bo'lishi kerak.")}) from None
        if index < 0:
            raise ValidationError({'index': _("Manfiy bo'lishi mumkin emas.")})

    file_field, started_field = f'{kind}_file_name', f'{kind}_started_at'
    session_field, next_field = f'{kind}_session', f'{kind}_next_index'
    sessions_field = f'{kind}_sessions'
    try:
        parsed = parse_moment(started_at, 'started_at', tz=dt_timezone.utc)
    except ValidationError:  # qurilma soati/formati xato bo'lsa ham bo'lak yo'qolmasin
        parsed = None
    with transaction.atomic():
        recording, _created = LessonRecording.objects.select_for_update().get_or_create(lesson=lesson)
        fields = []
        if not getattr(recording, file_field):
            setattr(recording, file_field, f'{lesson.room_name}-{kind}.webm')
            setattr(recording, started_field, parsed or timezone.now())
            fields += [file_field, started_field]
            if recording.status == LessonRecording.Status.PENDING:
                recording.status = LessonRecording.Status.RECORDING
                fields.append('status')
        path = settings.RECORDINGS_DIR / getattr(recording, file_field)
        _check_chunk_quota(kind=kind, lesson=lesson, path=path, incoming=chunk.size)
        if session and index is not None:
            started = list(getattr(recording, sessions_field) or [])
            if getattr(recording, session_field) == session:
                expected = getattr(recording, next_field)
                if index < expected:
                    return False  # allaqachon yozilgan bo'lak qayta kelgan — jim o'tkazamiz
            else:
                expected = 0
                setattr(recording, session_field, session)
                fields.append(session_field)
                # Yangi yozuv sessiyasi (ekran ulashish qayta yoqildi, sahifa yangilandi...): xom faylning qaerida va
                # brauzer soatida qachon boshlangani saqlanadi — birlashtirishda oradagi tanaffus shu bilan to'ldiriladi.
                # Yozuv davom etyapti: oldingi "tugadi" belgisi bekor, aks holda yozuv shu qismsiz yopilib ketardi
                ready_field = 'video_ready_at' if kind == 'video' else 'audio_finalized_at'
                if getattr(recording, ready_field):
                    setattr(recording, ready_field, None)
                    fields.append(ready_field)
                started.append({
                    'session': session,
                    'offset': path.stat().st_size if path.exists() else 0,
                    'started_at': parsed.isoformat() if parsed else None,
                })
                setattr(recording, sessions_field, started)
                fields.append(sessions_field)
            if index > expected and started:
                # Oradagi bo'lak(lar) yetib kelmagan: bori yoziladi, birlashtirish esa buni `merge_warning` ga ko'chiradi
                started[-1] = {**started[-1], 'missing': started[-1].get('missing', 0) + index - expected}
                setattr(recording, sessions_field, started)
                fields.append(sessions_field)
                logging.getLogger('apps').warning(
                    "recording %s: %d ta %s bo'lagi yetib kelmagan", recording.pk, index - expected, label,
                )
            setattr(recording, next_field, index + 1)
            fields.append(next_field)
        if recording.status in (LessonRecording.Status.MERGING, LessonRecording.Status.COMPLETED):
            # Yakuniy fayl bu bo'laksiz yig'ilyapti yoki yig'ilgan. Rad etsak brauzerdagi nusxa ham yo'qolishi mumkin,
            # shuning uchun yozib olamiz va xom fayllarni `prune_recordings` dan saqlab qolamiz
            message = LATE_CHUNK_WARNING % label
            if message not in recording.merge_warning:
                recording.merge_warning = f'{recording.merge_warning}\n{message}'.strip()
                fields.append('merge_warning')
                logging.getLogger('apps').warning('recording %s: %s', recording.pk, message)
        if fields:
            recording.save(update_fields=[*fields, 'updated_at'])
        with open(path, 'ab') as handle:
            for part in chunk.chunks():
                handle.write(part)
    return True


def upload_recording_audio_chunk(*, teacher: User, lesson: Lesson, chunk, started_at: str | None = None,
                                 session=None, index=None) -> bool:
    """Brauzerdan kelgan audio bo'lagini yozuv fayliga qo'shib boradi (format brauzer tomonidan belgilanadi, server
    hech narsani qayta kodlamaydi). `session`/`index` — takrorlanishdan himoya (qarang `_append_chunk`)."""
    return _append_chunk(
        kind='audio', teacher=teacher, lesson=lesson, chunk=chunk, started_at=started_at, session=session, index=index,
    )


def finalize_recording_audio(*, teacher: User, lesson: Lesson) -> None:
    """O'qituvchi 'audio yozuv tugadi' deb belgilaydi — video ham tayyor
    bo'lsa, fon jarayonida birlashtirish ishga tushadi."""
    from apps.live import services as live_services

    from .models import LessonRecording

    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi audio yozuvni yakunlashi mumkin."))
    recording = LessonRecording.objects.filter(lesson=lesson).first()
    if recording is None or not recording.audio_file_name:
        raise ValidationError(_('Bu darsga audio yuklanmagan.'))
    recording.audio_finalized_at = timezone.now()
    recording.save(update_fields=['audio_finalized_at', 'updated_at'])
    live_services.maybe_start_merge(lesson.id)


def upload_recording_video_chunk(*, teacher: User, lesson: Lesson, chunk, started_at: str | None = None,
                                 session=None, index=None) -> bool:
    """Brauzerdan (ekran/`getDisplayMedia`) kelgan video bo'lagini yozuv fayliga qo'shib boradi —
    `upload_recording_audio_chunk` bilan bir xil naqsh va himoya."""
    return _append_chunk(
        kind='video', teacher=teacher, lesson=lesson, chunk=chunk, started_at=started_at, session=session, index=index,
    )


def finalize_recording_video(*, teacher: User, lesson: Lesson) -> None:
    """O'qituvchi 'video yozuv tugadi' deb belgilaydi — audio ham tayyor
    bo'lsa, fon jarayonida birlashtirish ishga tushadi."""
    from apps.live import services as live_services

    from .models import LessonRecording

    if lesson.course.teacher_id != teacher.id:
        raise PermissionDenied(_("Faqat kurs o'qituvchisi video yozuvni yakunlashi mumkin."))
    recording = LessonRecording.objects.filter(lesson=lesson).first()
    if recording is None or not recording.video_file_name:
        raise ValidationError(_('Bu darsga video yuklanmagan.'))
    recording.video_ready_at = timezone.now()
    recording.save(update_fields=['video_ready_at', 'updated_at'])
    live_services.maybe_start_merge(lesson.id)


def publish_recording_message(lesson: Lesson, title: str):
    """Dars tugagach guruh chatga yozuv havolasini tashlaydi (board PDF uslubi)."""
    from django.db import transaction

    from apps.chat import realtime
    from apps.chat import services as chat_services
    from apps.chat.models import Message

    room = chat_services.ensure_course_room(lesson.course)
    message = Message.objects.create(
        room=room,
        sender=lesson.course.teacher,
        text=(
            f'🎥 "{title}" — dars video yozuvi tayyor!\n'
            f"Ko'rish (faqat platformada): /recordings/{lesson.id}"
        ),
        kind=Message.Kind.SYSTEM,
        system_key='recording_ready',
        system_params={'lesson_title': title, 'lesson_id': str(lesson.id)},
    )
    room.save(update_fields=['updated_at'])
    # send_message bilan bir xil: WebSocket'ga darhol tarqatamiz, aks holda
    # chat qayta ochilmaguncha (yoki sahifa yangilanmaguncha) ko'rinmay turadi.
    # robust: socket qatlami yiqilsa ham keyingi on_commit ishlari (bildirishnoma push'i) bajariladi, xato log'ga tushadi.
    transaction.on_commit(lambda: realtime.broadcast_message(message), robust=True)
    _notify_recording_ready(lesson, title)
    return message


def _notify_recording_ready(lesson: Lesson, title: str) -> None:
    """Yozuv tayyor bo'lganda guruh o'quvchilariga bildirishnoma ("Ochish" -> dars yozuvi sahifasi)."""
    import logging

    from apps.notifications.models import Notification
    from apps.notifications.services import send_notification

    student_ids = list(lesson.course.enrollments.filter(status=Enrollment.Status.APPROVED).values_list('student_id', flat=True))
    if not student_ids:
        return
    try:
        send_notification(
            sender=lesson.course.teacher, description=lambda: _('Dars yozuvi tayyor: %(title)s') % {'title': title},
            target_type=Notification.Target.USERS, user_ids=student_ids, kind='recording_ready',
            link_type='recording', link_id=str(lesson.id),
        )
    except Exception:  # noqa: BLE001 — bildirishnoma xatosi yozuv e'lonini to'xtatmasin
        logging.getLogger('apps').exception('recording_ready notification failed')
