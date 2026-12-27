"""Lessons views — yupqa qatlam: HTTP <-> service/selector."""
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.utils.translation import gettext_lazy as _
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.accounts.models import User
from apps.accounts.serializers import UserSerializer
from apps.core.parsers import JSONParser
from apps.core.limits import limited_text
from apps.core.permissions import RequirePerm
from apps.core.uploads import open_stored

from apps.accounts import consent

from . import attendance_summary, progress, selectors, services
from .filters import AttendanceFilter, LessonFilter
from .models import Attendance, Course, Enrollment
from .serializers import (
    AttendanceSerializer,
    CourseSerializer,
    EnrollmentSerializer,
    LessonRatingSerializer,
    LessonSerializer,
    RateLessonSerializer,
    ScheduleLessonsSerializer,
)


def _as_bool(value, default: bool) -> bool:
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


class CourseViewSet(viewsets.ModelViewSet):
    serializer_class = CourseSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]  # `avatar` rasmi multipart bilan yuklanadi

    @property
    def throttle_scope(self):
        """Taklif kodini taxmin qilib ko'rishdan himoya: `join` auth chegarasi (30/daq) bilan."""
        return 'auth' if getattr(self, 'action', None) in ('join', 'invite_preview') else None
    search_fields = ['title', 'subject']
    ordering_fields = ['created_at', 'title']

    def get_permissions(self):
        if self.action == 'create':
            return [RequirePerm('course.create')()]
        if self.action in ('update', 'partial_update', 'destroy'):
            return [RequirePerm('course.edit')()]
        if self.action in ('enroll', 'unenroll', 'catalog'):
            return [RequirePerm('course.enroll')()]
        if self.action == 'attendance_summary':
            return [RequirePerm('attendance.view')()]
        if self.action in ('progress', 'student_progress', 'student_payment'):
            return [RequirePerm('course.edit')()]  # faqat o'qituvchi (kurs egaligi progress.ensure_teacher'da tekshiriladi)
        if self.action in ('invite_link',):
            return [RequirePerm('course.edit')()]  # faqat o'qituvchi (kurs egaligi service'da tekshiriladi)
        if self.action in ('join', 'invite_preview', 'my_requests'):
            return [RequirePerm('course.enroll')()]
        if self.action in ('requests', 'respond_request'):
            return [RequirePerm('course.edit')()]  # faqat o'qituvchi (o'z kurslari service'da tekshiriladi)
        if self.action == 'schedule':
            return [RequirePerm('lesson.schedule')()]
        return [RequirePerm('course.view')()]

    def get_queryset(self):
        if self.action == 'catalog':
            return selectors.with_course_stats(
                selectors.catalog_for(self.request.user, self.request.query_params.get('teacher')), self.request.user,
            ).order_by('title')
        qs = selectors.courses_for(self.request.user)
        if self.action == 'list':
            # Speaking clublar guruh ro'yxatida chiqmaydi (alohida `/clubs/`); `?kind=club` yoki `?kind=all` — ixtiyoriy
            kind = self.request.query_params.get('kind', Course.Kind.GROUP)
            if kind in Course.Kind.values:
                qs = qs.filter(kind=kind)
        # ro'yxat/ko'rish uchun statistika oldindan yuklanadi; yozish amallarida (update/destroy...) kerak emas
        return selectors.with_course_stats(qs, self.request.user) if self.action in ('list', 'retrieve') else qs

    @action(detail=False)
    def catalog(self, request):
        """Yozilish uchun ochiq kurslar. `?teacher=<id yoki username>` — shu o'qituvchiniki. O'quvchiga `teacher` siz ro'yxat
        bo'sh (2026-12-20): u avval o'qituvchini username orqali topadi, platformadagi hamma guruh unga ko'rsatilmaydi."""
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @action(detail=True, url_path='attendance/summary')
    def attendance_summary(self, request, pk=None):
        """Davomat va fokus foizi: `?range=all|30d|month`. O'qituvchi — hamma o'quvchi; o'quvchi — faqat o'zi;
        ota-ona — tasdiqlangan bolalari."""
        range_key = request.query_params.get('range', 'all')
        if range_key not in attendance_summary.RANGES:
            raise ValidationError({'range': _("all, 30d yoki month bo'lishi kerak.")})
        return Response(attendance_summary.course_summary(
            course=self.get_object(), viewer=request.user, range_key=range_key,
        ))

    @action(detail=True, url_path='progress')
    def progress(self, request, pk=None):
        """O'qituvchi: kursdagi har o'quvchining umumiy progressi — to'lov, davomat, uy vazifalari, qo'shilgan sana.
        `?range=all|30d|month` (davomat davri), `?month=YYYY-MM` (to'lov oyi, standart joriy oy)."""
        range_key = request.query_params.get('range', 'all')
        if range_key not in attendance_summary.RANGES:
            raise ValidationError({'range': _("all, 30d yoki month bo'lishi kerak.")})
        return Response(progress.course_progress(
            course=self.get_object(), viewer=request.user, range_key=range_key,
            period=progress.parse_period(request.query_params.get('month')),
        ))

    @action(detail=True, url_path=r'students/(?P<student_id>[0-9a-fA-F-]{36})/progress')
    def student_progress(self, request, pk=None, student_id=None):
        """O'qituvchi: bitta o'quvchi — umumiy ko'rsatkichlar + har dars, har vazifa va oylik to'lov tarixi."""
        range_key = request.query_params.get('range', 'all')
        if range_key not in attendance_summary.RANGES:
            raise ValidationError({'range': _("all, 30d yoki month bo'lishi kerak.")})
        return Response(progress.student_progress(
            course=self.get_object(), viewer=request.user, student_id=consent.as_uuid(student_id, 'student'), range_key=range_key,
        ))

    @action(
        detail=True, methods=['put', 'delete'],
        url_path=r'students/(?P<student_id>[0-9a-fA-F-]{36})/payments/(?P<month>[0-9]{4}-[0-9]{2})',
    )
    def student_payment(self, request, pk=None, student_id=None, month=None):
        """O'qituvchi oyni to'langan deb belgilaydi: PUT `{amount?, note?}` (qayta chaqirish yangilaydi); DELETE — belgini olib tashlaydi."""
        course, student = self.get_object(), consent.as_uuid(student_id, 'student')
        period = progress.parse_period(month)
        if request.method == 'DELETE':
            progress.unmark_paid(course=course, viewer=request.user, student_id=student, period=period, request=request)
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(progress.mark_paid(
            course=course, viewer=request.user, student_id=student, period=period,
            amount=request.data.get('amount'), note=request.data.get('note'), request=request,
        ))

    @action(detail=True, methods=['get', 'post', 'delete'], url_path='invite-link')
    def invite_link(self, request, pk=None):
        """Taklif havolasi. GET — mavjudi (yo'q bo'lsa maydonlar `null`); POST — yangisini yaratadi (eskisi bekor)
        `{require_approval?, expires_in_days?}`; DELETE — bekor qiladi."""
        course = self.get_object()
        if request.method == 'DELETE':
            services.revoke_invite_link(teacher=request.user, course=course, request=request)
            return Response(status=status.HTTP_204_NO_CONTENT)
        if request.method == 'POST':
            approval = request.data.get('require_approval')
            if isinstance(approval, str):
                approval = approval.lower() in ('1', 'true', 'yes')
            data = services.create_invite_link(
                teacher=request.user, course=course, require_approval=approval,
                expires_in_days=request.data.get('expires_in_days'), request=request,
            )
            return Response(data, status=status.HTTP_201_CREATED)
        return Response(services.get_invite_link(teacher=request.user, course=course))

    @action(detail=False, methods=['post'])
    def join(self, request):
        """O'quvchi taklif kodi bilan guruhga qo'shiladi: `{code}` -> `{course_id, status: joined | pending}`."""
        return Response(services.join_by_code(student=request.user, code=request.data.get('code'), request=request))

    @action(detail=False)
    def subjects(self, request):
        """Kurs yaratishda tanlanadigan tayin fanlar ro'yxati — o'qituvchi
        o'zi fan nomini yozmaydi, shu ro'yxatdan tanlaydi. `label` so'rovning
        `Accept-Language`iga (uz/ru/en) mos tarjima qilingan."""
        return Response([
            {'value': value, 'label': str(label)} for value, label in Course.Subject.choices
        ])

    def perform_create(self, serializer):
        serializer.instance = services.create_course(
            teacher=self.request.user, request=self.request, **serializer.validated_data,
        )

    def perform_update(self, serializer):
        shown = {'title', 'description', 'avatar'} & set(serializer.validated_data)  # chat va ro'yxatlarda ko'rinadiganlari
        course = serializer.save()
        if shown:
            services.announce_course_updated(course, self.request)

    def perform_destroy(self, instance):
        services.delete_course(teacher=self.request.user, course=instance, request=self.request)

    @action(detail=True, methods=['post'])
    def enroll(self, request, pk=None):
        enrollment, created = services.enroll(
            course_id=pk, by_user=request.user,
            student_id=request.data.get('student_id'),
            student_ref=request.data.get('student'),
            request=request,
        )
        return Response(
            EnrollmentSerializer(enrollment).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=True, methods=['post'])
    def unenroll(self, request, pk=None):
        removed = services.unenroll(
            course_id=pk, by_user=request.user,
            student_id=request.data.get('student_id'), request=request,
        )
        return Response({'removed': removed})

    @action(detail=False, url_path='invite-preview')
    def invite_preview(self, request):
        """`?code=` — kod qaysi guruhniki (qo'shilmasdan)."""
        return Response(services.invite_preview(student=request.user, code=request.query_params.get('code')))

    @action(detail=False, url_path='my-requests')
    def my_requests(self, request):
        """O'quvchining tasdiq kutayotgan so'rovlari."""
        page = self.paginate_queryset(services.own_requests_for(request.user))
        return self.get_paginated_response(EnrollmentSerializer(page, many=True).data)

    @action(detail=False)
    def requests(self, request):
        """O'qituvchi kurslariga kelgan kutilayotgan yozilish so'rovlari — panel xabarnomasi."""
        qs = (
            Enrollment.objects
            .filter(course__teacher=request.user, course__is_active=True, status=Enrollment.Status.PENDING, invited_by__isnull=True)
            .select_related('student', 'course')
            .order_by('created_at')
        )
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(EnrollmentSerializer(page, many=True).data)

    @action(detail=False, methods=['get'])
    def invitations(self, request):
        """O'quvchi/ota-onaga kelgan o'qituvchi takliflari (javob kutayotgan) — `invited_by` o'qituvchi, `course_title`."""
        qs = services.invitations_for(request.user)
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(EnrollmentSerializer(page, many=True).data)

    @action(detail=False, methods=['post'], url_path='invitations/respond')
    def respond_invitation(self, request):
        """`{enrollment_id, action: accept | decline}` — o'quvchi yoki tasdiqlangan ota-ona."""
        enrollment = services.respond_invitation(
            user=request.user, enrollment_id=request.data.get('enrollment_id'), action=request.data.get('action'), request=request,
        )
        return Response(EnrollmentSerializer(enrollment).data)

    @action(detail=False, methods=['post'], url_path='requests/respond')
    def respond_request(self, request):
        enrollment = services.respond_enrollment(
            teacher=request.user,
            enrollment_id=request.data.get('enrollment_id'),
            action=request.data.get('action'),
            request=request,
        )
        return Response(EnrollmentSerializer(enrollment).data)

    @action(detail=True, methods=['post'])
    def schedule(self, request, pk=None):
        """Haftalik jadval asosida ko'plab darslarni avtomatik yaratadi."""
        course = self.get_object()
        ser = ScheduleLessonsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        lessons = services.schedule_recurring(
            teacher=request.user, course=course, request=request,
            **ser.validated_data,
        )
        return Response(
            {'count': len(lessons), 'lessons': LessonSerializer(lessons, many=True).data},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, url_path='search-students')
    def search_students(self, request, pk=None):
        """Guruhga qo'shish uchun o'quvchi qidirish, kursdagi holati bilan (2026-12-05 qoidasi):

        - username (yoki taklif kodi) — butun platformadan;
        - ism/familiya — faqat o'qituvchiga 1:1 yozgan (suhbati ochiq yoki kutilayotgan) o'quvchilar orasidan.
        Boshidagi `@` ixtiyoriy: `@ali` va `ali` bir xil."""
        course = self.get_object()
        if course.teacher_id != request.user.id and request.user.role not in ('admin', 'super_admin'):
            self.permission_denied(request, message="Faqat kurs o'qituvchisi qidiradi.")
        from apps.core.text import search_term

        q = search_term(request.query_params.get('q'))
        if len(q) < 2:
            return Response([])
        students = _invite_candidates(course.teacher, q)
        statuses = dict(
            course.enrollments.filter(student__in=students).values_list('student_id', 'status')
        )
        return Response([
            {**UserSerializer(s).data, 'enroll_status': statuses.get(s.id)}
            for s in students
        ])

    @action(detail=True)
    def students(self, request, pk=None):
        """Kursga yozilgan o'quvchilar — faqat kurs o'qituvchisi (va admin) ko'radi."""
        course = self.get_object()
        if course.teacher_id != request.user.id and request.user.role not in ('admin', 'super_admin'):
            self.permission_denied(request, message="Faqat kurs o'qituvchisi o'quvchilar ro'yxatini ko'radi.")
        if request.query_params.get('with_presence'):
            return Response(_students_with_presence_rows(request, course))
        qs = course.enrollments.select_related('student').order_by('student__first_name')
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(EnrollmentSerializer(page, many=True).data)


INVITE_SEARCH_LIMIT = 10


def _invite_candidates(teacher, q: str) -> list:
    """`search-students` natijasi: username/taklif kodi bo'yicha butun platformadan, ism bo'yicha faqat 1:1 suhbatdoshlar."""
    from django.db.models import Case, IntegerField, Value, When

    from apps.chat.contacts import merge_people
    from apps.chat.models import ChatRoom

    students = User.objects.filter(role=User.Role.STUDENT, is_active=True)
    by_username = list(
        students.filter(Q(username__icontains=q) | Q(invite_code__iexact=q))
        .annotate(rank=Case(When(username__iexact=q, then=Value(0)), When(username__istartswith=q, then=Value(1)),
                            default=Value(2), output_field=IntegerField()))
        .order_by('rank', 'username')[:INVITE_SEARCH_LIMIT]
    )
    partners = ChatRoom.objects.filter(
        kind=ChatRoom.Kind.DIRECT, teacher=teacher,
        direct_status__in=(ChatRoom.DirectStatus.ACTIVE, ChatRoom.DirectStatus.PENDING),
    ).values('student_id')
    named = students.filter(pk__in=partners)
    for word in q.split():
        named = named.filter(Q(first_name__icontains=word) | Q(last_name__icontains=word))
    by_name = list(named.order_by('first_name', 'last_name', 'username')[:INVITE_SEARCH_LIMIT])
    return merge_people(by_username, by_name, q, INVITE_SEARCH_LIMIT)


def _students_with_presence_rows(request, course) -> list:
    """Tasdiqlangan o'quvchilar + onlayn holati va oxirgi faolligi ("Onlayn", "10 daqiqa oldin")."""
    from apps.chat import presence

    students = list(
        User.objects.filter(
            enrollments__course=course, enrollments__status=Enrollment.Status.APPROVED,
        ).distinct().order_by('first_name', 'last_name', 'username')[:500]
    )
    online = presence.online_ids([s.id for s in students])
    rows = []
    for student in students:
        avatar = request.build_absolute_uri(student.avatar.url) if student.avatar else None
        rows.append({
            'id': str(student.id), 'name': student.get_full_name() or student.username,
            'username': student.username, 'avatar': avatar,
            'is_online': str(student.id) in online, 'last_seen': student.last_seen_at,
        })
    return rows


def _truthy(value) -> bool:
    return value is True or str(value).strip().lower() in ('true', '1', 'yes')


class LessonViewSet(viewsets.ModelViewSet):
    serializer_class = LessonSerializer
    filterset_class = LessonFilter  # course, status, student (ota-ona: farzand), starts_at__gte / starts_at__lte
    ordering_fields = ['starts_at']
    ordering = ['-starts_at']  # standart: YANGIDAN ESKIGA (Trello 83); eskidan yangiga kerak bo'lsa `?ordering=starts_at`

    def filter_queryset(self, queryset):
        """`?ordering=relevance` — "hozirgi" dars tepada (2026-12-05, guruh chatidagi "Darslar"): avval jonli darslar,
        keyin rejalashtirilgan kelgusi darslar (eng yaqini birinchi), oxirida o'tgan/tugagan/bekor qilinganlar (eng yangisi
        birinchi). Boshqa `ordering` qiymatlari odatdagidek ishlaydi."""
        queryset = super().filter_queryset(queryset)
        if self.action == 'list' and self.request.query_params.get('ordering') == 'relevance':
            queryset = selectors.order_by_relevance(queryset)
        return queryset

    def get_permissions(self):
        if self.action in ('create', 'bulk_create'):
            return [RequirePerm('lesson.schedule')()]
        if self.action in ('update', 'partial_update', 'destroy'):
            return [RequirePerm('lesson.edit')()]
        if self.action in ('finish', 'extend'):
            return [RequirePerm('lesson.finish')()]
        if self.action == 'cancel':
            return [RequirePerm('lesson.cancel')()]
        if self.action == 'rate':
            return [RequirePerm('lesson.rate')()]
        if self.action in ('recording_stream', 'board_preview'):
            # Video oqimi / doska rasmi imzolangan muddatli token bilan himoyalangan —
            # <video src> Authorization header yubora olmaydi
            return [AllowAny()]
        return [RequirePerm('lesson.view')()]

    def get_queryset(self):
        qs = selectors.lessons_for(self.request.user)
        if self.action in ('list', 'retrieve'):
            qs = selectors.with_my_reminder(selectors.with_card_stats(qs, self.request.user), self.request.user)
            if self.request.user.role == 'student':
                qs = selectors.with_student_marks(qs, self.request.user)
        return qs

    @transaction.atomic  # seriya va unga biriktirilgan test birga saqlanadi
    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        course = data.pop('course')
        recurrence = data.pop('recurrence', None)
        if recurrence:
            # `recurrence` bilan: shu dars va uning haftalik takrorlari bitta seriya sifatida yaratiladi
            lessons = services.schedule_series_from(
                teacher=self.request.user, course=course, starts_at=data['starts_at'],
                duration_min=data.get('duration_min') or 45, recurrence=recurrence,
                title=data.get('title', ''), note=data.get('note', ''), request=self.request,
            )
            quiz = data.get('quiz')
            if quiz is not None:
                services.update_lesson_quiz(teacher=self.request.user, lesson=lessons[0], quiz=quiz, request=self.request)
            serializer.instance = lessons[0]
            transaction.on_commit(lambda: services.notify_new_lessons(teacher=self.request.user, lessons=lessons, request=self.request))
            return
        serializer.instance = services.schedule_lesson(
            teacher=self.request.user, course=course, request=self.request, **data,
        )
        if not (_truthy(self.request.data.get('notify_students')) and services.is_today(serializer.instance)):
            transaction.on_commit(lambda: services.notify_new_lessons(
                teacher=self.request.user, lessons=[serializer.instance], request=self.request,
            ))
        # Bugunga bitta dars (2026-12-06): formada "o'quvchilarga xabar berilsinmi?" — `notify_students: true` bo'lsa
        if _truthy(self.request.data.get('notify_students')):
            self._students_notified = services.notify_today_lesson(
                teacher=self.request.user, lesson=serializer.instance, request=self.request,
            )

    def create(self, request, *args, **kwargs):
        self._students_notified = None
        response = super().create(request, *args, **kwargs)
        if self._students_notified is not None:
            response.data['students_notified'] = self._students_notified
        return response

    BULK_MAX = 50

    @action(detail=False, methods=['post'], url_path='bulk')
    def bulk_create(self, request):
        """Bir so'rovda bir nechta (turli kun/soatdagi) dars yaratish: `{course, lessons: [{title, starts_at,
        duration_min?, note?}, ...]}` (≤50). Hammasi yoki hech biri (birortasi xato bo'lsa hech narsa yaratilmaydi);
        xato — `{"lessons": {"<indeks>": {maydon: [xabar]}}}`. Haftalik takrorlanish uchun odatdagidek `recurrence`."""
        from django.db import transaction

        course_id = request.data.get('course')
        items = request.data.get('lessons')
        if not isinstance(items, list) or not items:
            raise ValidationError({'lessons': _("Kamida bitta dars yuboring.")})
        if len(items) > self.BULK_MAX:
            raise ValidationError({'lessons': _("Bir vaqtda %(n)s tadan ko'p dars qo'shib bo'lmaydi.") % {'n': self.BULK_MAX}})
        errors, parsed = {}, []
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                errors[str(index)] = {'non_field_errors': [_("Noto'g'ri dars ma'lumoti.")]}
                continue
            ser = self.get_serializer(data={**item, 'course': item.get('course') or course_id})
            if ser.is_valid():
                parsed.append(dict(ser.validated_data))
            else:
                errors[str(index)] = ser.errors
        if errors:
            raise ValidationError({'lessons': errors})
        with transaction.atomic():
            lessons = []
            for data in parsed:
                course = data.pop('course')
                data.pop('recurrence', None)  # ommaviy qo'shishda alohida takrorlanish yo'q
                lessons.append(services.schedule_lesson(teacher=request.user, course=course, request=request, **data))
        transaction.on_commit(lambda: services.notify_new_lessons(teacher=request.user, lessons=lessons, request=request))
        return Response(
            {'count': len(lessons), 'lessons': LessonSerializer(lessons, many=True, context={'request': request}).data},
            status=status.HTTP_201_CREATED,
        )

    @transaction.atomic  # seriyani surish rad etilsa, shu darsning o'zi ham o'zgarmay qoladi
    def perform_update(self, serializer):
        # `quiz` Lesson modelining o'z maydoni emas (Quiz'ning `lesson` FK'si
        # orqali teskari bog'lanadi) — shuning uchun `serializer.save()`dan
        # OLDIN chiqarib olib, alohida service orqali qo'llaymiz.
        has_quiz = 'quiz' in serializer.validated_data
        quiz = serializer.validated_data.pop('quiz', None)
        scope = self.request.query_params.get('scope', 'one')
        if scope not in ('one', 'series'):
            raise ValidationError({'scope': _("'one' yoki 'series' bo'lishi kerak.")})
        new_course = serializer.validated_data.get('course')
        if new_course is not None and new_course.id != serializer.instance.course_id                 and new_course.teacher_id != self.request.user.id:
            # darsni faqat o'z kursingizga ko'chirish mumkin (2026-12-06 audit)
            raise ValidationError({'course': _("Darsni faqat o'z kursingizga ko'chira olasiz.")})
        old_start, old_course_id = serializer.instance.starts_at, serializer.instance.course_id
        services.check_lesson_move(
            lesson=serializer.instance, course=new_course, starts_at=serializer.validated_data.get('starts_at'))
        lesson = serializer.save()
        moved = [lesson]
        if scope == 'series' and lesson.recurrence_id:
            changes = {
                field: getattr(lesson, field) for field in ('title', 'note', 'duration_min')
                if field in serializer.validated_data
            }
            if lesson.course_id != old_course_id:
                changes['course'] = lesson.course
            moved += services.apply_to_series(
                lesson=lesson, course_id=old_course_id, changes=changes, shift=lesson.starts_at - old_start)
        if lesson.course_id != old_course_id:
            services.detach_foreign_work(moved)
        if lesson.starts_at != old_start:
            services.lesson_rescheduled(teacher=self.request.user, lesson=lesson, old_start=old_start, moved=moved)
        if has_quiz:
            services.update_lesson_quiz(
                teacher=self.request.user, lesson=lesson, quiz=quiz, request=self.request,
            )

    def perform_destroy(self, instance):
        services.delete_lesson(teacher=self.request.user, lesson=instance, request=self.request)

    @action(detail=False, methods=['get'])
    def conflicts(self, request):
        """Vaqt to'qnashuvi: `?start=<ISO vaqt>&duration=<daqiqa>[&exclude=<dars id>]` — o'qituvchining shu vaqtga to'g'ri
        keladigan boshqa darslari. Javob: `{has_conflict, lessons: [...]}`."""
        if request.user.role != User.Role.TEACHER:
            raise PermissionDenied(_("Faqat o'qituvchi uchun."))
        return Response(services.lesson_conflicts(
            teacher=request.user, start=request.query_params.get('start'),
            duration=request.query_params.get('duration'), exclude=request.query_params.get('exclude'),
        ))

    @action(detail=True, methods=['get'])
    def waiting(self, request, pk=None):
        """Darsga kirish ekrani: hozir xonada kutayotgan o'quvchilar. `{waiting_count, total_count, students}`
        (`students` ro'yxati — faqat o'qituvchiga)."""
        from apps.live import services as live_services

        return Response(live_services.lesson_waiting(user=request.user, lesson_id=pk))

    @action(detail=True, methods=['get'], url_path='board')
    def board(self, request, pk=None):
        """`GET /board/{id}/` bilan bir xil (yozuv sahifasi uchun qulay manzil)."""
        from apps.board import services as board_services

        return Response(board_services.get_board(user=request.user, lesson_id=pk))

    @action(detail=True, methods=['get'], url_path='board/pdf')
    def board_pdf(self, request, pk=None):
        """Doska PDF — dars tugagandan keyin ham ishlaydi."""
        from apps.board import services as board_services

        path = board_services.pdf_file(user=request.user, lesson_id=pk)
        response = FileResponse(open_stored(path), content_type='application/pdf')
        response['Content-Disposition'] = 'inline; filename="doska.pdf"'
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    @action(
        detail=True, methods=['get'], url_path=r'board/preview/(?P<index>\d+)',
        permission_classes=[AllowAny], authentication_classes=[],
    )
    def board_preview(self, request, pk=None, index=None):
        """Doska sahifasining kichik rasmi (PNG) — imzolangan muddatli havola bilan (`recording` javobidagi
        `board_page_previews[].image_url`); `<img src>` Authorization sarlavhasi yubora olmaydi."""
        from django.http import HttpResponse

        from .models import Lesson as LessonModel

        try:
            lesson = LessonModel.objects.get(pk=pk)
        except (LessonModel.DoesNotExist, ValueError, TypeError):
            raise NotFound(_('Dars topilmadi.'))
        png = services.board_preview_png(lesson=lesson, index=int(index), token=request.query_params.get('t') or '')
        response = HttpResponse(png, content_type='image/png')
        response['Cache-Control'] = 'private, max-age=3600'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    @action(detail=True, methods=['post'])
    def finish(self, request, pk=None):
        """Darsni yakunlash. `recording_title` — video yozuvga o'qituvchi
        beradigan nom (bo'sh bo'lsa dars nomi olinadi); yozuv guruh chatga tushadi."""
        lesson = self.get_object()
        lesson = services.finish_lesson(
            teacher=request.user, lesson=lesson,
            recording_title=request.data.get('recording_title') or '',
            request=request,
            # `post_recording`: yozuv tayyor bo'lganda guruhga xabar va bildirishnoma boradimi. Yuborilmasa — o'qituvchi darsga
            # kirgach tanlagani (`recording-choice`), u ham yo'q bo'lsa true
            post_recording=_as_bool(request.data.get('post_recording'), True if lesson.post_recording is None else lesson.post_recording),
        )
        return Response(LessonSerializer(lesson).data)

    @action(detail=True, methods=['post'])
    def extend(self, request, pk=None):
        """Jonli darsni uzaytirish: `{minutes, current_duration_min?}`. Ustiga chiqib qolgan keyingi darslar ham shuncha
        suriladi va javobdagi `shifted` da qaytadi."""
        lesson, moved = services.extend_lesson(
            teacher=request.user, lesson=self.get_object(), minutes=request.data.get('minutes'),
            current_duration_min=request.data.get('current_duration_min'), request=request,
        )
        data = LessonSerializer(lesson, context=self.get_serializer_context()).data
        data['shifted'] = [
            {
                'id': str(item.id), 'title': item.title or item.course.title, 'course_title': item.course.title,
                'old_starts_at': old_start.isoformat(), 'starts_at': item.starts_at.isoformat(),
            }
            for item, old_start in moved
        ]
        return Response(data)

    @action(detail=True, methods=['get', 'patch'], url_path='recording-choice')
    def recording_choice(self, request, pk=None):
        """Darsga kirgach o'qituvchidan so'raladi: "Dars yozuvi tayyor bo'lgach guruhga tashlansinmi?". `PATCH {post_recording: bool}` —
        tanlov saqlanadi (dars tugaganda `post_recording` yuborilmasa shu ishlatiladi); `GET` -> `{post_recording: true|false|null,
        decided: bool}` (`null` — hali tanlanmagan, ya'ni so'rash kerak). Faqat dars o'qituvchisi."""
        lesson = self.get_object()
        if lesson.course.teacher_id != request.user.id:
            self.permission_denied(request, message="Faqat dars o'qituvchisi tanlay oladi.")
        if request.method == 'PATCH':
            value = request.data.get('post_recording')
            if not isinstance(value, bool):
                raise ValidationError({'post_recording': _("true yoki false bo'lishi kerak.")})
            lesson.post_recording = value
            lesson.save(update_fields=['post_recording', 'updated_at'])
        return Response({'post_recording': lesson.post_recording, 'decided': lesson.post_recording is not None})

    @action(detail=True, methods=['get', 'patch'], url_path='recording-control')
    def recording_control(self, request, pk=None):
        """Dars yozilsinmi (server yozadi, hamma qurilmada bir xil). `PATCH {enabled: bool}` — boshlash yoki to'xtatish; `GET` ->
        `{enabled: true|false|null, decided, active, server_recording}`. Faqat dars o'qituvchisi."""
        from apps.live import recording

        lesson = self.get_object()
        if request.method == 'PATCH':
            return Response(recording.choose(teacher=request.user, lesson=lesson, enabled=request.data.get('enabled'), request=request))
        return Response(recording.info(user=request.user, lesson=lesson))

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Darsni bekor qilish (o'chirmasdan): `?scope=one|series`. Jadvalda `cancelled` holatida qoladi, o'quvchilarga
        bildirishnoma boradi."""
        lesson = self.get_object()
        targets = services.cancel_lesson(
            teacher=request.user, lesson=lesson, scope=request.query_params.get('scope', 'one'), request=request,
        )
        lesson.refresh_from_db()
        return Response({**LessonSerializer(lesson).data, 'cancelled_count': len(targets)})

    @action(detail=True, methods=['post'])
    def rate(self, request, pk=None):
        lesson = self.get_object()
        if lesson.status != 'finished':
            raise ValidationError(_('Faqat tugagan darsga baho berish mumkin.'))
        if not lesson.course.enrollments.filter(
            student=request.user, status=Enrollment.Status.APPROVED,
        ).exists():
            raise PermissionDenied(_("Siz bu kursga yozilmagansiz."))
        if not Attendance.objects.filter(lesson=lesson, student=request.user, joined_at__isnull=False).exists():
            raise PermissionDenied(_("Faqat darsda qatnashgan o'quvchi darsni baholay oladi."))
        ser = RateLessonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        from .models import LessonRating
        rating, created = LessonRating.objects.update_or_create(
            lesson=lesson, student=request.user,
            defaults=ser.validated_data,
        )
        return Response(
            LessonRatingSerializer(rating).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=True)
    def ratings(self, request, pk=None):
        lesson = self.get_object()
        qs = lesson.ratings.select_related('student').order_by('-created_at')
        user = request.user
        if lesson.course.teacher_id != user.id and user.role != User.Role.ADMIN:
            # baho va izohni sinfdoshlar ko'rmaydi: o'quvchiga faqat o'zi qo'ygani, ota-onaga — bolalariniki (2026-12-06)
            if user.role == User.Role.PARENT:
                from apps.accounts.selectors import approved_children

                qs = qs.filter(student__in=approved_children(user))
            else:
                qs = qs.filter(student=user)
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(LessonRatingSerializer(page, many=True).data)

    @action(detail=True, methods=['post', 'delete'], url_path='reminder')
    def reminder(self, request, pk=None):
        """Shaxsiy eslatma: `POST {minutes_before?}` (1-1440, berilmasa umumiy sozlama) / `DELETE` — bekor qilish."""
        if request.method == 'DELETE':
            services.clear_reminder(user=request.user, kind='lesson', target_id=pk)
            return Response(status=status.HTTP_204_NO_CONTENT)
        pref = services.set_lesson_reminder(user=request.user, lesson_id=pk, minutes_before=request.data.get('minutes_before'))
        return Response({'has_reminder': True, 'minutes_before': pref.minutes_before})

    @action(detail=True, methods=['get', 'delete'], url_path='recording')
    def recording(self, request, pk=None):
        """GET — yozuv holati + muddatli stream havolasi; DELETE — o'qituvchi o'chiradi."""
        lesson = self.get_object()
        if request.method == 'DELETE':
            services.delete_recording(teacher=request.user, lesson=lesson)
            return Response(status=204)
        return Response(services.recording_info(user=request.user, lesson=lesson))

    @action(detail=True, methods=['post'], url_path='recording/share')
    def recording_share(self, request, pk=None):
        """O'qituvchi tayyor yozuvni guruh chatiga yuboradi (havola bilan xabar). Javob: `{ok, message_id}`."""
        lesson = self.get_object()
        message = services.share_recording(teacher=request.user, lesson=lesson)
        return Response({'ok': True, 'message_id': str(message.id)}, status=status.HTTP_201_CREATED)

    @action(
        detail=True, methods=['post'], url_path='recording/audio',
        parser_classes=[MultiPartParser, FormParser],
    )
    def recording_audio_chunk(self, request, pk=None):
        """O'qituvchi brauzeridan audio bo'lagi (chunk) — dars davomida
        ketma-ket, har 30-60 soniyada yuboriladi. Brauzer barcha
        ishtirokchilar ovozini ichkarida (Web Audio API) aralashtirib
        yuboradi — server faqat diskka yozadi, CPU sarflamaydi."""
        lesson = self.get_object()
        chunk = request.FILES.get('chunk')
        if not chunk:
            raise ValidationError({'chunk': _("Fayl bo'lagi yuborilmadi.")})
        services.upload_recording_audio_chunk(
            teacher=request.user, lesson=lesson, chunk=chunk,
            started_at=request.data.get('started_at') or None,
            session=request.data.get('session'), index=request.data.get('index'),
        )
        return Response(status=204)

    @action(detail=True, methods=['post'], url_path='recording/audio/finalize')
    def recording_audio_finalize(self, request, pk=None):
        """O'qituvchi audio yuklashni tugatdi — video ham tayyor bo'lsa,
        fon jarayonida birlashtirish boshlanadi."""
        lesson = self.get_object()
        services.finalize_recording_audio(teacher=request.user, lesson=lesson)
        return Response(status=204)

    @action(
        detail=True, methods=['post'], url_path='recording/video',
        parser_classes=[MultiPartParser, FormParser],
    )
    def recording_video_chunk(self, request, pk=None):
        """O'qituvchi brauzeridan video bo'lagi (chunk) — ekranning o'zi
        (`getDisplayMedia`), audio bilan bir xil naqshda."""
        lesson = self.get_object()
        chunk = request.FILES.get('chunk')
        if not chunk:
            raise ValidationError({'chunk': _("Fayl bo'lagi yuborilmadi.")})
        services.upload_recording_video_chunk(
            teacher=request.user, lesson=lesson, chunk=chunk,
            started_at=request.data.get('started_at') or None,
            session=request.data.get('session'), index=request.data.get('index'),
        )
        return Response(status=204)

    @action(detail=True, methods=['post'], url_path='recording/video/finalize')
    def recording_video_finalize(self, request, pk=None):
        """O'qituvchi video yuklashni tugatdi — audio ham tayyor bo'lsa,
        fon jarayonida birlashtirish boshlanadi."""
        lesson = self.get_object()
        services.finalize_recording_video(teacher=request.user, lesson=lesson)
        return Response(status=204)

    @action(
        detail=True, methods=['get'], url_path='recording/stream',
        permission_classes=[AllowAny], authentication_classes=[],
    )
    def recording_stream(self, request, pk=None):
        """Video oqimi — faqat imzolangan MUDDATLI token bilan (recording_info
        beradi). Auth header kerak emas (<video src> uchun); doimiy URL yo'q,
        Content-Disposition: inline — brauzer pleerda ochadi."""
        from .models import Lesson as LessonModel

        try:
            lesson = LessonModel.objects.get(pk=pk)
        except (LessonModel.DoesNotExist, ValueError, TypeError):
            raise NotFound(_('Dars topilmadi.'))
        path = services.recording_stream_path(
            lesson=lesson, token=request.query_params.get('t') or '',
        )
        return _ranged_video_response(request, path)


class _FileSlice:
    """Range so'rov uchun chegaralangan fayl oqimi (xotiraga yuklamasdan)."""

    def __init__(self, fileobj, length):
        self._f = fileobj
        self._remaining = length

    def read(self, size=8192):
        if self._remaining <= 0:
            return b''
        chunk = self._f.read(min(size, self._remaining))
        self._remaining -= len(chunk)
        return chunk

    def close(self):
        self._f.close()


_VIDEO_CONTENT_TYPES = {'.mp4': 'video/mp4', '.webm': 'video/webm', '.mkv': 'video/x-matroska', '.m4a': 'audio/mp4'}
# Bir javobda beriladigan eng ko'p bayt. Brauzer o'tkazib yuborganda `bytes=X-` (fayl oxirigacha) so'raydi; ASGI (uvicorn)
# ostida Django sinxron oqimni to'liq xotiraga yig'ib, keyin yuboradi — butun qoldiq RAMga tushib, birinchi bayt kechikadi
# va shu ishchi jarayondagi boshqa so'rovlar ham sekinlashadi. Qisqa 206 bo'lak so'rab, pleer qolganini o'zi qayta so'raydi.
MAX_VIDEO_CHUNK = 4 * 1024 * 1024


def _ranged_video_response(request, path):
    """Videoni HTTP Range bilan beradi — pleer o'tkazib ko'ra oladi (seek).
    inline: brauzer "saqlash" emas, pleerda ochadi.

    Content-Type fayl kengaytmasiga qarab tanlanadi — Track Egress+ffmpeg
    birlashtirish endi `.webm` (VP8+Opus, qayta kodlashsiz) chiqaradi,
    eski/fallback yozuvlar `.mp4` bo'lishi ham mumkin."""
    import re

    content_type = _VIDEO_CONTENT_TYPES.get(path.suffix.lower(), 'video/mp4')
    try:
        size = path.stat().st_size
    except FileNotFoundError:
        raise NotFound(_('Fayl serverda topilmadi.')) from None
    range_header = request.META.get('HTTP_RANGE', '')
    match = re.match(r'bytes=(\d{1,18})-(\d{0,18})(?!\d)', range_header)
    if match and match.group(2) and int(match.group(2)) < int(match.group(1)):  # teskari oraliq (RFC 9110): e'tiborga olinmaydi
        match = None
    if size == 0:  # bo'sh fayl: `seek(-1)` 500 bermasin
        response = HttpResponse(b'', content_type=content_type)
        response['Content-Length'] = '0'
    elif match:
        start = int(match.group(1))
        end = min(int(match.group(2)) if match.group(2) else size - 1, size - 1)
        start = min(start, size - 1)
        end = min(end, start + MAX_VIDEO_CHUNK - 1)
        length = end - start + 1
        f = open_stored(path)
        f.seek(start)
        response = FileResponse(_FileSlice(f, length), status=206, content_type=content_type)
        response['Content-Range'] = f'bytes {start}-{end}/{size}'
        response['Content-Length'] = str(length)
    else:
        response = FileResponse(open_stored(path), content_type=content_type)
        response['Content-Length'] = str(size)
    response['Accept-Ranges'] = 'bytes'
    response['Content-Disposition'] = 'inline'
    response['Cache-Control'] = 'private, no-store'
    return response


class AttendanceViewSet(viewsets.ReadOnlyModelViewSet):
    """Davomat hisoboti: o'qituvchi -> o'z darslari, o'quvchi -> o'zi, ota-ona -> tasdiqlangan bolalari."""

    serializer_class = AttendanceSerializer
    filterset_class = AttendanceFilter  # lesson, student, course, from, to
    http_method_names = ['get', 'head', 'options', 'patch']

    def get_permissions(self):
        return [RequirePerm('attendance.view')()]

    def get_queryset(self):
        qs = selectors.attendance_for(self.request.user)
        if self.request.user.role == User.Role.PARENT:  # `analytics` roziligi o'chiq farzandlarning davomati ota-onaga ko'rinmaydi
            denied = consent.denied_student_ids(
                qs.values_list('student_id', flat=True).distinct(), 'analytics',
            )
            if denied:
                qs = qs.exclude(student_id__in=denied)
        return qs

    def partial_update(self, request, *args, **kwargs):
        """PATCH /attendance/<id>/ — o'qituvchi izohi (`teacher_note`) va kechikish sababi (`late_reason`); faqat shu dars o'qituvchisi."""
        record = self.get_object()
        if request.user.role != User.Role.TEACHER or record.lesson.course.teacher_id != request.user.pk:
            raise PermissionDenied(_("Faqat shu dars o'qituvchisi izoh qo'sha oladi."))
        data = request.data
        unknown = set(data) - {'teacher_note', 'late_reason'}
        if unknown:
            raise ValidationError({field: _("Bu maydonni o'zgartirib bo'lmaydi.") for field in sorted(unknown)})
        if 'teacher_note' in data:
            record.teacher_note = limited_text(data['teacher_note'], 'teacher_note', 2000)
        if 'late_reason' in data:
            record.late_reason = limited_text(data['late_reason'], 'late_reason', 200)
        record.save(update_fields=['teacher_note', 'late_reason', 'updated_at'])
        return Response(self.get_serializer(record).data)

    def list(self, request, *args, **kwargs):
        """Sahifadagi qatorlar uchun e'tibor/fokus ma'lumotlari bitta guruhli yuklash bilan (har qatorga alohida so'rov emas)."""
        student_param = request.query_params.get('student')
        if student_param and request.user.role == User.Role.PARENT:
            student = consent.approved_child(request.user, student_param)
            consent.require(student, 'analytics')  # yopiq bo'lsa 403 `consent_required` (jim bo'sh ro'yxat emas)
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        rows = list(page if page is not None else queryset)
        context = {**self.get_serializer_context(), 'extras': selectors.attendance_extras(rows)}
        data = self.get_serializer(rows, many=True, context=context).data
        return self.get_paginated_response(data) if page is not None else Response(data)
