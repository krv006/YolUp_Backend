"""Lessons selector layer — "kim nimani ko'radi" qoidalari bitta joyda.

Ota-ona faqat TASDIQLANGAN bog'lanishdagi bolasining ma'lumotini ko'radi —
bu rozilik modelining texnik kafolati.
"""
from datetime import timedelta

from django.db.models import (
    Avg, Case, CharField, Count, Exists, F, FloatField, IntegerField, OuterRef, Prefetch, Q, QuerySet, Subquery, Value, When,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.models import ParentChildLink, User

from .models import Attendance, Course, Enrollment, FocusEvent, Lesson, LessonRating, LessonRecording

_APPROVED = ParentChildLink.Status.APPROVED
_ENROLLED = Enrollment.Status.APPROVED


def courses_for(user: User) -> QuerySet[Course]:
    if user.role == User.Role.TEACHER:
        return Course.objects.filter(teacher=user)
    if user.role == User.Role.STUDENT:
        return Course.objects.filter(enrollments__student=user, enrollments__status=_ENROLLED)
    if user.role == User.Role.PARENT:
        return Course.objects.filter(
            enrollments__status=_ENROLLED,
            enrollments__student__parent_links__parent=user,
            enrollments__student__parent_links__status=_APPROVED,
        ).distinct()
    return Course.objects.all()


def catalog_for(user: User, teacher_ref=None) -> QuerySet[Course]:
    """Yozilish uchun ochiq (yopiq bo'lmagan) guruhlar. `teacher_ref` — o'qituvchi id'si yoki username'i (`@` ixtiyoriy, aniq mos).
    O'quvchi faqat tanlagan o'qituvchisining guruhlarini ko'radi: `teacher_ref` bo'lmasa — bo'sh."""
    import uuid

    from apps.core.text import search_term

    qs = Course.objects.filter(is_active=True, is_listed=True, kind=Course.Kind.GROUP)
    ref = search_term(teacher_ref)
    if not ref:
        return qs.none() if user.role == User.Role.STUDENT else qs
    qs = qs.filter(teacher__is_active=True, teacher__is_approved=True)
    try:
        return qs.filter(teacher_id=uuid.UUID(ref))
    except ValueError:
        return qs.filter(teacher__username__iexact=ref)


def with_course_stats(qs: QuerySet[Course], user: User) -> QuerySet[Course]:
    """Kurslar ro'yxati uchun: o'qituvchi (JOIN), o'quvchilar soni (sub-so'rov) va shu foydalanuvchining yozilish holati
    (bitta prefetch) — serializer har kurs uchun alohida so'rov yubormasligi uchun."""
    approved = Enrollment.objects.filter(course=OuterRef('pk'), status=_ENROLLED).order_by().values('course').annotate(c=Count('pk')).values('c')
    return qs.select_related('teacher').annotate(
        list_student_count=Coalesce(Subquery(approved, output_field=IntegerField()), 0),
    ).prefetch_related(Prefetch('enrollments', queryset=Enrollment.objects.filter(student=user), to_attr='my_enrollments'))


def ratings_for_teacher(teacher: User) -> QuerySet[LessonRating]:
    """O'qituvchining BARCHA darslariga qo'yilgan baholar (talaba fikri bilan) —
    eng yangisi birinchi. O'qituvchining o'z profilida ham, admin panelida
    ham ishlatiladi (apps.accounts.views)."""
    return LessonRating.objects.filter(
        lesson__course__teacher=teacher, lesson__is_deleted=False,
    ).select_related('lesson', 'lesson__course', 'student')


def rating_summary(ratings) -> dict:
    """Baholar to'plami bo'yicha: o'rtacha (1 xona), jami soni va har yulduz soni. Baho bo'lmasa `average: null`."""
    from django.db.models import Count

    counts = {str(i): 0 for i in range(5, 0, -1)}
    for row in ratings.order_by().values('stars').annotate(n=Count('id')):
        if str(row['stars']) in counts:
            counts[str(row['stars'])] = row['n']
    total = sum(counts.values())
    average = round(sum(int(k) * v for k, v in counts.items()) / total, 1) if total else None
    return {'average': average, 'count': total, 'distribution': counts}


def lessons_for(user: User) -> QuerySet[Lesson]:
    qs = Lesson.objects.select_related('course')
    if user.role == User.Role.TEACHER:
        return qs.filter(course__teacher=user)
    if user.role == User.Role.STUDENT:
        return qs.filter(
            course__enrollments__student=user, course__enrollments__status=_ENROLLED,
        )
    if user.role == User.Role.PARENT:
        return qs.filter(
            course__enrollments__status=_ENROLLED,
            course__enrollments__student__parent_links__parent=user,
            course__enrollments__student__parent_links__status=_APPROVED,
        ).distinct()
    return qs


def with_my_reminder(qs: QuerySet[Lesson], user: User) -> QuerySet[Lesson]:
    """`my_reminder_minutes`: shu foydalanuvchi shu darsga qo'ygan shaxsiy eslatma (yo'q bo'lsa null)."""
    from .models import ReminderPref

    return qs.annotate(my_reminder_minutes=Subquery(
        ReminderPref.objects.filter(user=user, kind=ReminderPref.Kind.LESSON, target_id=OuterRef('pk')).values('minutes_before')[:1],
        output_field=IntegerField(),
    ))


def with_student_marks(qs: QuerySet[Lesson], user: User) -> QuerySet[Lesson]:
    """O'quvchi ro'yxati uchun: `my_rating_value` (o'zi qo'ygan yulduz) va `my_attended` (tugagan darsda true/false,
    aks holda null) — frontend davomatni alohida so'ramasligi uchun."""
    from django.db.models import BooleanField, Case, Exists, Value, When

    rating = LessonRating.objects.filter(lesson=OuterRef('pk'), student=user).values('stars')[:1]
    present = Attendance.objects.filter(lesson=OuterRef('pk'), student=user, joined_at__isnull=False)
    return qs.annotate(
        my_rating_value=Subquery(rating, output_field=IntegerField()),
        my_attended=Case(
            When(status=Lesson.Status.FINISHED, then=Exists(present)), default=Value(None), output_field=BooleanField(null=True),
        ),
    )


def joined_by(moment, prefix: str = '') -> Q:
    """Enrollment shu `moment` (dars vaqti) gacha guruhda bo'lganmi: `joined_at` bo'lsa u, bo'lmasa (eski yozuvlar) `created_at`.
    `prefix` — enrollmentga o'tish yo'li (masalan `course__enrollments__`). Davomat hisoblarining HAMMASI shu qoidadan foydalanadi."""
    in_group = Q(**{f'{prefix}joined_at__lte': moment}) | Q(**{f'{prefix}joined_at__isnull': True, f'{prefix}created_at__lte': moment})
    # guruhdan chiqib qaytgan o'quvchining yo'qlik davridagi darslari unga taalluqli emas
    return in_group & ~Q(**{f'{prefix}absent_from__lte': moment, f'{prefix}absent_to__gt': moment})


def counts_for(moment, *, lesson, student, prefix: str = '') -> Q:
    """Dars shu a'zoga davomatda sanaladimi: dars boshlanganda guruhda bo'lgan (`joined_by`) YOKI dars o'rtasida qabul qilinib,
    darsga kirgan. Dars o'rtasida qabul qilinib, kirmagan o'quvchiga dars sanalmaydi ("kelmadi" emas)."""
    return joined_by(moment, prefix) | Q(Exists(Attendance.objects.filter(lesson=lesson, student=student, joined_at__isnull=False)))


def began_at_expr(ref=F, prefix: str = ''):
    """`Lesson.began_at` ning bazadagi ifodasi: birinchi jonli boshlangan payt, bo'lmasa rejadagi vaqt. `ref` — `F` yoki `OuterRef`."""
    return Coalesce(ref(f'{prefix}first_live_at'), ref(f'{prefix}live_started_at'), ref(f'{prefix}starts_at'))


def with_enrolled_at_lesson(qs: QuerySet[Lesson], name: str) -> QuerySet[Lesson]:
    """`name` — dars sanaladigan tasdiqlangan o'quvchilar soni (`counts_for`; darsdan keyin qo'shilganlar sanalmaydi)."""
    return qs.annotate(**{name: Coalesce(Subquery(
        Enrollment.objects.filter(course=OuterRef('course_id'), status=_ENROLLED).filter(counts_for(
            began_at_expr(OuterRef), lesson=OuterRef(OuterRef('pk')), student=OuterRef('student_id')))
        .order_by().values('course').annotate(c=Count('pk')).values('c')[:1],
        output_field=IntegerField(),
    ), 0)})


def with_attended_members(qs: QuerySet[Lesson], name: str) -> QuerySet[Lesson]:
    """`name` — darsga kirganlar soni, `with_enrolled_at_lesson` bilan BIR XIL tarkibdan: guruhdan chiqib ketgan o'quvchi
    davomati sanalmaydi, aks holda foiz 100 dan oshib ketadi."""
    member = Enrollment.objects.filter(  # darsga kirgan a'zoga dars doim sanaladi (`counts_for`)
        course=OuterRef('lesson__course_id'), student=OuterRef('student_id'), status=_ENROLLED,
    )
    attended = Attendance.objects.filter(Exists(member), lesson=OuterRef('pk'), joined_at__isnull=False)
    return qs.annotate(**{name: Coalesce(Subquery(
        attended.order_by().values('lesson').annotate(c=Count('pk')).values('c')[:1], output_field=IntegerField(),
    ), 0)})


def with_lesson_number(qs: QuerySet[Lesson]) -> QuerySet[Lesson]:
    """`card_number` — guruhdagi tartib raqami (N-dars): bekor qilinmagan darslar ichida shu darsgacha bo'lganlar soni.
    Mavzusiz (takrorlanuvchi jadvaldan yaratilgan) darslar bir xil kurs nomi bilan chiqmasligi uchun."""
    return qs.annotate(card_number=Coalesce(Subquery(
        Lesson.objects.filter(course=OuterRef('course_id'), starts_at__lte=OuterRef('starts_at'))
        .exclude(status=Lesson.Status.CANCELLED).order_by().values('course').annotate(c=Count('pk')).values('c')[:1],
        output_field=IntegerField(),
    ), 0))


def lesson_numbers(course_id) -> dict:
    """{dars_id: N} — bitta guruhning bekor qilinmagan darslari vaqt bo'yicha (materiallar uchun, bitta so'rov)."""
    ids = Lesson.objects.filter(course_id=course_id).exclude(status=Lesson.Status.CANCELLED).order_by('starts_at', 'created_at').values_list('id', flat=True)
    return {lesson_id: number for number, lesson_id in enumerate(ids, start=1)}


def recording_running_q(now=None) -> Q:
    """Yozuv hozir haqiqatan ketyaptimi (REC belgisi). Holat `recording` dars oxirigacha qoladi, shuning uchun u yetarli emas:

    - yuklangan har tomon `finalize` qilingan bo'lsa, mijoz yozishni to'xtatgan. Yangi sessiya bu belgini bekor qiladi
      (`services._append_chunk`), telefonda navbatda qolgan shu sessiya bo'lagi esa yo'q. Sessiya yubormaydigan eski
      mijoz qayta boshlaganini bilib bo'lmaydi, uning `finalize` i hisobga olinmaydi;
    - `finalize` yubormagan mijozda bo'laklar `FILE_IDLE_AFTER` dan beri kelmasa, yozuv to'xtagan. Kechikkan bo'lakni
      yoshiga qarab ajratib bo'lmaydi: sekin tarmoqda yozuv davom etayotgan paytdagi bo'lak ham xuddi shunday keladi.

    Server yozuvi (Egress) bo'lak yubormaydi, shuning uchun u yakunlanmagan ekan ketyapti (`egress_id` bo'sh —
    o'qituvchi to'xtatgan)."""
    from apps.live.services import FILE_IDLE_AFTER

    now = now or timezone.now()
    egress_running = Q(egress_done_at__isnull=True, egress_files__isnull=False) & ~Q(egress_files=[]) & ~Q(egress_id='')
    video_done = Q(video_ready_at__isnull=False) & ~Q(video_session='')
    audio_done = Q(audio_finalized_at__isnull=False) & ~Q(audio_session='')
    stopped = (video_done | audio_done) & (video_done | Q(video_file_name='')) & (audio_done | Q(audio_file_name=''))
    # Server yozuvi to'xtatilgan, qurilma esa hech narsa yubormagan bo'lsa — bo'lak ham yo'q
    egress_only = ~Q(egress_files=[]) & Q(egress_files__isnull=False, video_file_name='', audio_file_name='')
    chunks_running = Q(updated_at__gte=now - FILE_IDLE_AFTER) & ~stopped & ~egress_only
    return Q(status=LessonRecording.Status.RECORDING) & (chunks_running | egress_running)


RECORDING_EMPTY_AFTER = timedelta(minutes=3)  # dars tugagach shuncha vaqtda hech narsa kelmasa yozuv chiqmagan
_NO_FILES = Q(file_name='', mp4_file_name='', video_file_name='', audio_file_name='')
_EGRESS_PENDING = Q(egress_done_at__isnull=True, egress_files__isnull=False) & ~Q(egress_files=[])  # `live.egress.waiting`


def recording_ready_q(now=None) -> Q:
    """Yozuvni hozir ochib bo'ladimi: tayyor va MP4 nusxani kutmayapti (`transcode.is_converting` ning so'rovdagi ko'rinishi)."""
    from .transcode import CONVERTING, HIDE_MAX

    since = (now or timezone.now()) - HIDE_MAX
    converting = Q(convert_required=True, mp4_file_name='', mp4_error__in=['', CONVERTING]) & (
        Q(ended_at__gte=since) | Q(ended_at__isnull=True, created_at__gte=since))
    return Q(status=LessonRecording.Status.COMPLETED) & ~Q(file_name='', mp4_file_name='') & ~converting


def recording_listed_q(is_owner: bool, now=None) -> Q:
    """Yozuv ro'yxatlarda chiqadimi — dars kartasi, Materiallar va sonlar uchun BITTA qoida. O'quvchi va ota-ona faqat
    tayyorini ko'radi; o'qituvchi tayyorlanayotganini ham (server yozuvida fayl nomi dars tugagachgina yoziladi)."""
    return ~_NO_FILES | _EGRESS_PENDING if is_owner else recording_ready_q(now)


def recording_statuses(is_owner: bool, now=None) -> QuerySet[LessonRecording]:
    """`listed` va `state` (`recording | processing | ready | failed` yoki null) qo'shilgan yozuvlar. O'quvchi va
    ota-onaga faqat `ready`."""
    now = now or timezone.now()
    whens = [When(recording_ready_q(now), then=Value('ready'))]
    if is_owner:
        ended = Q(lesson__status=Lesson.Status.FINISHED)
        whens += [
            When(status=LessonRecording.Status.FAILED, then=Value('failed')),
            When(recording_running_q(now) & Q(lesson__status=Lesson.Status.LIVE), then=Value('recording')),
            When(ended & (~_NO_FILES | _EGRESS_PENDING), then=Value('processing')),
            When(ended & Q(ended_at__lt=now - RECORDING_EMPTY_AFTER), then=Value('failed')),
            When(ended, then=Value('processing')),
        ]
    return LessonRecording.objects.annotate(
        listed=Case(When(recording_listed_q(is_owner, now), then=Value(True)), default=Value(False)),
        state=Case(*whens, default=Value(None), output_field=CharField()),
    )


def with_card_stats(qs: QuerySet[Lesson], user: User) -> QuerySet[Lesson]:
    """Darslar ro'yxati kartalari uchun hisoblagichlarni BITTA so'rovda qo'shadi (har dars uchun alohida so'rov
    ketmasligi uchun): o'quvchilar soni, qatnashganlar, hozir xonadagilar, seriya oxiri, `user` ga berilgan vazifa."""
    from apps.homework import selectors as homework_selectors
    from apps.homework.models import Assignment
    from apps.quizzes.models import Quiz

    recordings = recording_statuses(user.role not in (User.Role.STUDENT, User.Role.PARENT))

    def count(model, **filters):
        key = next(iter(filters))
        return Coalesce(Subquery(
            model.objects.filter(**filters).order_by().values(key.split('__')[0]).annotate(c=Count('pk')).values('c')[:1],
            output_field=IntegerField(),
        ), 0)

    return with_attended_members(with_enrolled_at_lesson(with_lesson_number(qs), 'card_students'), 'card_members_attended').annotate(
        card_attended=count(Attendance, lesson=OuterRef('pk'), joined_at__isnull=False),
        card_present=count(Attendance, lesson=OuterRef('pk'), joined_at__isnull=False, left_at__isnull=True),
        # Shu darsda barcha o'quvchilarning oynadan chiqishlari jami (o'qituvchi hisoboti)
        card_focus_exits=count(FocusEvent, lesson=OuterRef('pk'), kind=FocusEvent.Kind.EXIT),
        # Har dars uchun alohida so'rov ketmasligi uchun (avval: test, o'rtacha baho, baholar soni — 3 ta/dars)
        card_rating_count=count(LessonRating, lesson=OuterRef('pk')),
        card_avg_rating=Subquery(
            LessonRating.objects.filter(lesson=OuterRef('pk')).order_by().values('lesson').annotate(a=Avg('stars')).values('a')[:1],
            output_field=FloatField(),
        ),
        card_quiz_id=Subquery(
            Quiz.objects.filter(lesson=OuterRef('pk')).order_by('created_at').values('id')[:1],
        ),
        card_series_end=Subquery(
            Lesson.objects.filter(recurrence_id=OuterRef('recurrence_id')).order_by('-starts_at').values('starts_at')[:1],
        ),
        # REC belgisi
        card_recording_running=Exists(LessonRecording.objects.filter(recording_running_q(), lesson=OuterRef('pk'))),
        # Dars kartasidagi yozuv: Materiallar bilan bir xil qoida
        card_has_recording=Coalesce(Subquery(recordings.filter(lesson=OuterRef('pk')).values('listed')[:1]), False),
        card_recording_status=Subquery(recordings.filter(lesson=OuterRef('pk')).values('state')[:1]),
        # Yozuv boshlangan vaqt yoki null (ilova dars taymerini shundan hisoblaydi)
        card_recording_started=Subquery(
            LessonRecording.objects.filter(lesson=OuterRef('pk'), status=LessonRecording.Status.RECORDING)
            .annotate(started=Coalesce('video_started_at', 'audio_started_at', 'created_at')).values('started')[:1],
        ),
    ).prefetch_related(Prefetch(
        'assignments', queryset=homework_selectors.for_viewer(
            Assignment.objects.exclude(status=Assignment.Status.DRAFT), user).order_by('created_at'),
        to_attr='card_assignments',
    ))


def focus_summary(lesson, student, end=None) -> dict:
    """Fokus jurnalidan chiqish-qaytish TAHLILI (EduTech.docx: ota-ona nazorati).

    Har bir `exit` keyingi `return` bilan juftlanadi:
      - jami tashqarida bo'lgan vaqt (sekund)
      - eng uzun yo'qlik (sekund)
      - to'liq taymlayn: qachon chiqdi, qachon qaytdi, qancha turdi
    Qaytmagan chiqish (dars oxirigacha) taymlaynda `returned_at: null` bo'ladi
    va davomiyligi chegara sifatida dars tugashi/`left_at` gacha hisoblanadi.
    """
    events = list(
        lesson.focus_events.filter(student=student).order_by('created_at')
        .values_list('kind', 'created_at')
    )
    att = lesson.attendances.filter(student=student).first()
    return focus_summary_from(events, end or (att.left_at if att and att.left_at else None))


def focus_summary_from(events, left_at) -> dict:
    """`focus_summary` ning sof hisob qismi: `events` — [(kind, vaqt), ...] (vaqt bo'yicha), `left_at` — darsdan chiqqan
    vaqt (qaytmagan chiqish davomiyligi shungacha hisoblanadi). Ro'yxatlarda bazaga qayta murojaat qilmaslik uchun ajratilgan."""
    timeline = []
    total = 0.0
    longest = 0.0
    open_exit = None
    for kind, at in events:
        if kind == 'exit' and open_exit is None:
            open_exit = at
        elif kind == 'return' and open_exit is not None:
            seconds = max(0.0, (at - open_exit).total_seconds())
            timeline.append({
                'left_at': open_exit, 'returned_at': at, 'seconds': round(seconds),
            })
            total += seconds
            longest = max(longest, seconds)
            open_exit = None
    if open_exit is not None:
        # qaytmadi — davomiyligi darsdan chiqqan/dars tugagan vaqtgacha
        end = left_at
        seconds = max(0.0, (end - open_exit).total_seconds()) if end else None
        timeline.append({
            'left_at': open_exit, 'returned_at': None,
            'seconds': round(seconds) if seconds is not None else None,
        })
        if seconds:
            total += seconds
            longest = max(longest, seconds)
    return {
        'exits': sum(1 for k, _ in events if k == 'exit'),
        'away_seconds': round(total),
        'longest_seconds': round(longest),
        'timeline': timeline,
    }


def attendance_extras(rows) -> dict:
    """Davomat ro'yxati sahifasi uchun hamma qo'shimcha ma'lumotni BITTA guruhli yuklash bilan oladi: e'tibor tekshiruvlari,
    fokus hodisalari va ogohlantirishlar (avval har qator uchun ~6 ta alohida so'rov ketardi: 20 qatorda 124 SQL)."""
    from collections import defaultdict

    from django.db.models import Count, Q

    from .models import AttentionCheck, FocusAlert, FocusEvent

    lessons = {row.lesson_id for row in rows}
    students = {row.student_id for row in rows}
    if not rows:
        return {'checks': {}, 'events': {}, 'alerts': set()}
    checks = {
        (item['lesson_id'], item['student_id']): (item['total'], item['answered'])
        for item in AttentionCheck.objects.filter(asked_checks_q(), lesson_id__in=lessons, student_id__in=students).order_by()
        .values('lesson_id', 'student_id').annotate(total=Count('id'), answered=Count('id', filter=Q(answered_at__isnull=False)))
    }
    events = defaultdict(list)
    for lesson_id, student_id, kind, at in (
        FocusEvent.objects.filter(lesson_id__in=lessons, student_id__in=students).order_by('created_at')
        .values_list('lesson_id', 'student_id', 'kind', 'created_at')
    ):
        events[(lesson_id, student_id)].append((kind, at))
    alerts = set(FocusAlert.objects.filter(lesson_id__in=lessons, student_id__in=students).values_list('lesson_id', 'student_id'))
    return {'checks': checks, 'events': events, 'alerts': alerts}


def asked_checks_q() -> Q:
    """Diqqat hisobiga faqat vaqti KELGAN tekshiruvlar kiradi: jadval darsga kirishda oldindan tuziladi."""
    return Q(due_at__lte=timezone.now())


def attendance_for(user: User) -> QuerySet[Attendance]:
    qs = Attendance.objects.select_related('lesson', 'lesson__course', 'student')
    if user.role == User.Role.TEACHER:
        return qs.filter(lesson__course__teacher=user)
    if user.role == User.Role.STUDENT:
        return qs.filter(student=user)
    if user.role == User.Role.PARENT:
        return qs.filter(
            student__parent_links__parent=user,
            student__parent_links__status=_APPROVED,
        )
    return qs


def video_stats_by_teacher() -> dict:
    """Admin panel > Storage — har bir o'qituvchida nechta tayyor
    dars-yozuvi (video) borligi + platformadagi jami video soni.
    Faqat `COMPLETED` yozuvlar hisoblanadi (merge tugab, foydalanishga
    tayyor bo'lgan fayllar — `LessonRecording.Status`)."""
    from django.db.models import Count

    rows = (
        LessonRecording.objects
        .filter(status=LessonRecording.Status.COMPLETED, lesson__is_deleted=False)
        .values(
            'lesson__course__teacher_id',
            'lesson__course__teacher__first_name',
            'lesson__course__teacher__last_name',
            'lesson__course__teacher__username',
        )
        .annotate(video_count=Count('id'))
        .order_by('-video_count')
    )
    teachers = []
    total = 0
    for row in rows:
        full_name = f"{row['lesson__course__teacher__first_name']} {row['lesson__course__teacher__last_name']}".strip()
        teachers.append({
            'teacher_id': str(row['lesson__course__teacher_id']),
            'teacher_name': full_name or row['lesson__course__teacher__username'],
            'video_count': row['video_count'],
        })
        total += row['video_count']
    return {'total_videos': total, 'teachers': teachers}


def order_by_relevance(qs: QuerySet[Lesson]) -> QuerySet[Lesson]:
    """"Hozirgi" dars tepada: 0 — jonli; 1 — rejalashtirilgan, bugundan boshlab (eng yaqini birinchi);
    2 — qolgani: tugagan, bekor qilingan, o'tib ketgan (eng yangisi birinchi)."""
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    upcoming = Q(status=Lesson.Status.SCHEDULED, starts_at__gte=today)
    return qs.annotate(
        _bucket=Case(
            When(status=Lesson.Status.LIVE, then=Value(0)), When(upcoming, then=Value(1)), default=Value(2),
            output_field=IntegerField(),
        ),
        _soon=Case(When(upcoming, then=F('starts_at')), default=None),
    ).order_by('_bucket', F('_soon').asc(nulls_last=True), '-starts_at', 'id')
