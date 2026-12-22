"""Quizzes views — yupqa qatlam: HTTP <-> service/selector.

Biznes-logika services.py da, ko'rish huquqi selectors.py da, ruxsatlar
apps.core.permissions registry'sida.
"""
import uuid

from django.db.models import Count, F, IntegerField, OuterRef, Prefetch, Q, Subquery, Window
from django.db.models.functions import Coalesce
from django.db.models.functions import RowNumber
from django.http import HttpResponse
from django.utils.translation import gettext_lazy as _
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.parsers import JSONParser
from apps.core.permissions import RequirePerm, TestCreationAllowed

from . import ai_answers, ai_jobs, ai_usage, attempts_export, export, google_forms_api, selectors, services
from .filters import QuizFilter
from .models import AiQuizJob, AnswerResponse, Question, Quiz, QuizAttempt, QuizDraft
from .serializers import (
    AiQuizCreateSerializer,
    AiQuizJobSerializer,
    GroupReadSerializer,
    ImportSaveSerializer,
    AttemptListSerializer,
    AttemptResultSerializer,
    AttemptSubmitSerializer,
    QuizAssignSerializer,
    QuizCreateSerializer,
    QuizDetailSerializer,
    QuizListSerializer,
    QuizTakeSerializer,
    QuizUpdateSerializer,
)

_STAFF_ROLES = (User.Role.TEACHER, User.Role.ADMIN, User.Role.SUPER_ADMIN)


def _get_quiz(user: User, pk) -> Quiz:
    """Faqat foydalanuvchi ko'rishga haqli test qaytariladi — aks holda
    boshqa kursning testi ko'rinmasin (queryset scoped, 404, apps.lessons
    bilan bir xil naqsh)."""
    try:
        return selectors.quizzes_for(user).get(pk=pk)
    except (Quiz.DoesNotExist, ValueError, TypeError):
        raise NotFound(_('Test topilmadi.'))


def _import_response(request, preview: dict) -> Response:
    """Import so'rovida `topic` bo'lsa — natija DARHOL doimiy `draft` test
    sifatida saqlanadi (201, to'liq test tafsiloti + `warnings`); aks holda
    eski xatti-harakat: hech narsa saqlanmaydigan preview (200)."""
    if 'topic' not in request.data:
        return Response(preview)
    serializer = ImportSaveSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    quiz = services.save_imported_quiz(
        teacher=request.user, preview=preview, topic=data['topic'], course=data.get('course'),
        subject=data.get('subject', ''), title=data.get('title', ''),
    )
    payload = dict(QuizDetailSerializer(quiz, context={'request': request}).data)
    payload['warnings'] = preview.get('warnings', [])
    return Response(payload, status=status.HTTP_201_CREATED)


class QuizListCreateView(generics.ListCreateAPIView):
    filterset_class = QuizFilter  # course, lesson, subject, status, is_copy
    search_fields = ['topic', 'title']
    ordering_fields = ['created_at', 'due_at', 'opens_at']

    def get_permissions(self):
        perm = 'quiz.create' if self.request.method == 'POST' else 'quiz.view'
        return [RequirePerm(perm)(), TestCreationAllowed()]

    def get_queryset(self):
        return selectors.quizzes_for(self.request.user)

    def get_serializer_class(self):
        return QuizListSerializer

    def create(self, request, *args, **kwargs):
        as_draft = request.data.get('status') == Quiz.Status.DRAFT
        serializer = QuizCreateSerializer(data=request.data, context={'draft': as_draft, 'request': request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        quiz = services.create_quiz(
            teacher=request.user, course=data.get('course'), subject=data.get('subject', ''),
            lesson=data.get('lesson'), topic=data['topic'],
            title=data.get('title', ''), description=data.get('description', ''),
            due_at=data.get('due_at'), opens_at=data.get('opens_at'), questions=data['questions'],
            groups=data.get('groups'), status=Quiz.Status.DRAFT if as_draft else Quiz.Status.PUBLISHED,
            student_ids=data.get('student_ids'), time_limit_minutes=data.get('time_limit_minutes'),
            max_attempts=data.get('max_attempts'), questions_per_attempt=data.get('questions_per_attempt'),
        )
        return Response(
            QuizDetailSerializer(quiz, context={'request': request}).data, status=status.HTTP_201_CREATED,
        )


class QuizImportView(APIView):
    """`.docx` yoki `.xlsx` fayldan test savollarini parse qilib preview
    qaytaradi — hech narsa saqlanmaydi. O'qituvchi ko'rib chiqib,
    `QuizListCreateView` orqali (course/title bilan birga) haqiqiy testni
    yaratadi."""

    parser_classes = [MultiPartParser, FormParser]

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request):
        result = services.import_quiz_file(upload=request.FILES.get('file'))
        return _import_response(request, result)


class QuizAiGenerateView(APIView):
    """O'qituvchi material (PDF/Word/PowerPoint/Excel/matn) yuklaydi, ixtiyoriy ravishda imtihon qoidalari
    (`rules_file` yoki `rules_text`) ham: AI qoidalarga qarab to'liq test tuzadi (bo'limlar, matn parchalari,
    turli savol turlari, tartib); qoidalar berilmasa — oddiy variantli test. Ish fonda bajariladi: javob darhol
    `202` (+ ish id'si), tayyor bo'lgach `GET .../{id}/` da `quiz` (qoralama test) paydo bo'ladi."""

    parser_classes = [MultiPartParser, FormParser]

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def get(self, request):
        jobs = AiQuizJob.objects.filter(teacher=request.user)[:50]
        return Response(AiQuizJobSerializer(jobs, many=True).data)

    def post(self, request):
        serializer = AiQuizCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        job = ai_jobs.create_job(
            teacher=request.user, uploads=request.FILES.getlist('file'), course=data.get('course'),
            subject=data.get('subject', ''), topic=data['topic'], title=data.get('title', ''),
            standard=data.get('standard', ''), question_count=data['question_count'], language=data.get('language', ''),
            rules_upload=request.FILES.get('rules_file'), rules_text=data.get('rules_text', ''),
            material_text_value=data.get('material_text', ''), exam_name=data.get('exam_name', ''),
        )
        return Response(AiQuizJobSerializer(job).data, status=status.HTTP_202_ACCEPTED)


class QuizAiJobDetailView(APIView):
    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def get(self, request, pk):
        try:
            job = AiQuizJob.objects.get(pk=pk, teacher=request.user)
        except (AiQuizJob.DoesNotExist, ValueError, TypeError):
            raise NotFound(_('Ish topilmadi.'))
        return Response(AiQuizJobSerializer(job).data)


class QuizGoogleDocImportView(APIView):
    """Ochiq (public — "Havolaga ega har kim ko'ra oladi") Google Docs
    havolasidan test savollarini parse qilib preview qaytaradi. OAuth
    kerak emas — `QuizImportView` bilan bir xil preview shakli."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request):
        result = services.import_google_doc(url=request.data.get('url'))
        return _import_response(request, result)


class QuizTextImportView(APIView):
    """Joylangan matndan (masalan ChatGPT yozgan savollar) test: `POST {text}` — preview, `topic` bilan —
    darhol qoralama test. Format `.docx` import bilan bir xil ("1. Savol", "A) variant", "Javob: B")."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request):
        result = services.import_text(text=request.data.get('text'))
        return _import_response(request, result)


class QuizQuestionImageView(APIView):
    """Savol rasmini yuklash: `POST` multipart `file` (PNG/JPG/WEBP/GIF, 5 MB gacha) → `{id, url}`.
    `id` savolning `image` maydoniga yuboriladi."""

    parser_classes = [MultiPartParser, FormParser]

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request):
        image = services.create_question_image(teacher=request.user, upload=request.FILES.get('file'))
        return Response({'id': image.id, 'url': request.build_absolute_uri(image.file.url)}, status=status.HTTP_201_CREATED)


class QuizSuggestAnswersView(APIView):
    """To'g'ri javobi belgilanmagan savollar uchun AI taklifi (masalan Google Form importidan keyin). HECH NARSA SAQLANMAYDI:
    o'qituvchi taklifni tekshirib, muharrirda o'zi tasdiqlaydi. Faqat test egasi."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        if not services._is_owner(quiz, request.user):
            raise PermissionDenied(_('Bu test sizga tegishli emas.'))
        with ai_usage.usage_scope(request.user, 'quiz', quiz.pk):
            return Response(ai_answers.suggest_answers(quiz=quiz))


class QuizGoogleFormImportView(APIView):
    """Ochiq Google Forms havolasidan savol/variant matnini o'qib preview
    qaytaradi. TO'G'RI JAVOBLAR ANIQLANMAYDI (Google buni ochiq sahifaga
    yubormaydi) — barcha savol `warnings`da, o'qituvchi preview'da
    to'g'ri variantni o'zi belgilaydi."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request):
        result = services.import_google_form(url=request.data.get('url'))
        return _import_response(request, result)


class GoogleFormsStatusView(APIView):
    """`GET /quizzes/google-forms/status/` -> `{enabled}`: Google bilan ulanib import sozlanganmi (kalitlar bormi)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def get(self, request):
        return Response({'enabled': google_forms_api.enabled()})


class GoogleFormsConnectView(APIView):
    """`POST /quizzes/google-forms/connect/ {url, nonce}` -> `{auth_url}`. `url` — formaning TAHRIRLASH havolasi, `nonce` — front-end
    yaratgan tasodifiy kalit (natijani shu kalit bilan so'raydi). Front-end `auth_url` ni alohida oynada ochadi."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request):
        if not google_forms_api.enabled():
            raise ValidationError({'detail': _("Google bilan ulanish hozircha sozlanmagan.")})
        form_id = google_forms_api.form_id_from_url(request.data.get('url'))
        nonce = google_forms_api.valid_nonce(request.data.get('nonce'))
        return Response({'auth_url': google_forms_api.authorize_url(user=request.user, form_id=form_id, nonce=nonce)})


class GoogleFormsCallbackView(APIView):
    """Google shu manzilga qaytaradi (`code`, `state`). Formani o'qib natija (yoki xato) `nonce` ostida keshga qo'yiladi; foydalanuvchi
    ko'radigan oyna "yopishingiz mumkin" deydi. Token saqlanmaydi."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            state = google_forms_api.read_state(request.query_params.get('state'))
        except ValidationError:
            return self._page(_("Ulanish muddati tugagan. Bu oynani yopib, qaytadan urinib ko'ring."), status=400)
        code = request.query_params.get('code')
        if request.query_params.get('error') or not code:
            error = str(_("Google ulanishi bekor qilindi."))
        else:
            error = ''
            try:
                token = google_forms_api.exchange_code(code)
                preview = google_forms_api.convert(google_forms_api.fetch_form(state['f'], token))
                if not preview['questions']:
                    error = str(_("Formadan birorta ham qo'llab-quvvatlanadigan savol topilmadi."))
            except ValidationError as exc:
                message = next(iter(exc.detail.values())) if isinstance(exc.detail, dict) else exc.detail
                error = str(message[0] if isinstance(message, list) else message)
        if error:
            google_forms_api.store_result(state['u'], state['n'], error=error)
            return self._page(error)
        google_forms_api.store_result(state['u'], state['n'], preview=preview)
        return self._page(_("Tayyor! Bu oynani yopib, YolUp'ga qayting."))

    @staticmethod
    def _page(text, status=200):
        from html import escape

        html = (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>YolUp</title>'
                f'<p style="font:18px sans-serif;padding:28px;text-align:center">{escape(str(text))}</p><script>setTimeout(function(){{window.close()}},1200)</script>')
        response = HttpResponse(html, content_type='text/html; charset=utf-8', status=status)
        response['Cache-Control'] = 'no-store'
        response['Referrer-Policy'] = 'no-referrer'  # manzildagi kod begona sahifaga oshkor bo'lmasin
        return response


class GoogleFormsResultView(APIView):
    """`GET /quizzes/google-forms/result/<nonce>/` -> `{status: pending|ready|error, preview?, error?}` (front-end natija chiqquncha so'raydi).
    `POST` (`topic` va boshqalar, `import-google-form/` kabi) — tayyor natijadan darhol qoralama test yaratadi (201)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def get(self, request, key):
        return Response(google_forms_api.load_result(request.user.pk, key))

    def post(self, request, key):
        result = google_forms_api.load_result(request.user.pk, key)
        if result['status'] != 'ready':
            raise ValidationError({'detail': _("Google natijasi hali tayyor emas yoki muddati tugagan.")})
        return _import_response(request, result['preview'])


_TEMPLATE_CONTENT_TYPES = {
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
}


class QuizTemplateView(APIView):
    """Bo'sh shablon faylni yuklab olish — `?type=docx|xlsx&count=10`.

    E'TIBOR: query parametr ataylab `type` (`format` EMAS) — DRF'ning o'zi
    `format` nomli query parametrni content-negotiation uchun band qilib
    qo'ygan (mos renderer topilmasa, 404 qaytaradi — `format=docx` ishlatilsa
    shu tuzoqqa tushib qolamiz).

    Qaytgan fayl `QuizImportView` orqali to'ldirib qaytadan import qilinishi
    uchun mo'ljallangan (`apps.quizzes.template_export`)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def get(self, request):
        fmt = (request.query_params.get('type') or 'docx').lower()
        content = services.build_quiz_template(fmt=fmt, count=request.query_params.get('count'))
        content_type = _TEMPLATE_CONTENT_TYPES.get(fmt, 'application/octet-stream')
        response = HttpResponse(content, content_type=content_type)
        response['Content-Disposition'] = f'attachment; filename="test_shabloni.{fmt}"'
        return response


class QuizExportView(APIView):
    """Testni yuklab olish: `?type=pdf|docx|xlsx|csv|json&mode=student|teacher` (standart: pdf, student).

    `student` — o'quvchiga tarqatish uchun (javob kaliti YO'Q), `teacher` — javoblar va Listening skripti bilan.
    Faqat test egasi (o'qituvchi). E'TIBOR: parametr `type` (DRF'ning `format`i content-negotiation uchun band)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def get(self, request, pk):
        import re

        quiz = _get_quiz(request.user, pk)
        fmt = (request.query_params.get('type') or 'pdf').lower()
        mode = (request.query_params.get('mode') or 'student').lower()
        data = QuizDetailSerializer(quiz, context={'request': request}).data
        try:
            content, content_type = export.export_quiz(dict(data), fmt=fmt, mode=mode)
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        name = re.sub(r'[^A-Za-z0-9._-]+', '_', f"{quiz.title or quiz.topic}_{mode}").strip('_')[:80] or 'test'
        response = HttpResponse(content, content_type=content_type)
        response['Content-Disposition'] = f'attachment; filename="{name}.{fmt}"'
        return response


class QuizAttemptsExportView(APIView):
    """Test natijalari: `?type=xlsx|csv` (standart xlsx) — har o'quvchining har urinishi va savollar bo'yicha javobi.
    Faqat test egasi (o'qituvchi)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def get(self, request, pk):
        import re

        quiz = _get_quiz(request.user, pk)
        fmt = (request.query_params.get('type') or 'xlsx').lower()
        attempts = selectors.attempts_for(request.user, quiz).select_related('student').prefetch_related(
            Prefetch('answers', queryset=AnswerResponse.objects.all()),
        )
        try:
            content, content_type = attempts_export.build_attempts_export(quiz, list(attempts), fmt)
        except ValueError as exc:
            raise ValidationError({'type': str(exc)})
        name = re.sub(r'[^A-Za-z0-9._-]+', '_', f"{quiz.title or quiz.topic}_natijalar").strip('_')[:80] or 'natijalar'
        response = HttpResponse(content, content_type=content_type)
        response['Content-Disposition'] = f'attachment; filename="{name}.{fmt}"'
        return response


class QuizNotAttemptedView(APIView):
    """Test berilgan o'quvchilardan uni hali topshirmaganlar (guruhsiz testda bo'sh ro'yxat)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def get(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        students = services.audience_students(quiz).exclude(quiz_attempts__quiz=quiz)
        rows = []
        for student in sorted(students, key=lambda u: (u.get_full_name() or u.username).lower()):
            avatar = student.avatar.url if student.avatar else None
            rows.append({
                'id': str(student.id), 'name': student.get_full_name() or student.username,
                'username': student.username,
                'avatar_url': request.build_absolute_uri(avatar) if avatar else None,
            })
        return Response(rows)


class QuizAudienceView(APIView):
    """Testni guruhning qaysi o'quvchilari ocha oladi: `GET` — guruhdagi hamma o'quvchi `{assigned, attempted,
    can_attend}` bilan; `PUT {student_ids: [...]}` — faqat shularga berish (bo'sh ro'yxat — hammaga)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def _payload(self, request, quiz):
        from apps.lessons.models import Enrollment

        rows = []
        if quiz.course_id:
            restricted = set(quiz.assigned_students.values_list('pk', flat=True))
            attempted = set(QuizAttempt.objects.filter(quiz=quiz).values_list('student_id', flat=True))
            students = User.objects.filter(
                enrollments__course_id=quiz.course_id, enrollments__status=Enrollment.Status.APPROVED,
            ).distinct()
            for student in sorted(students, key=lambda u: (u.get_full_name() or u.username).lower()):
                avatar = student.avatar.url if student.avatar else None
                assigned = not restricted or student.pk in restricted
                rows.append({
                    'id': str(student.id), 'name': student.get_full_name() or student.username,
                    'username': student.username,
                    'avatar_url': request.build_absolute_uri(avatar) if avatar else None,
                    'assigned': assigned, 'can_attend': assigned, 'attempted': student.pk in attempted,
                })
        return {
            'restricted': quiz.assigned_students.exists(), 'total': len(rows),
            'assigned_count': sum(1 for r in rows if r['assigned']), 'students': rows,
        }

    def get(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        return Response(self._payload(request, quiz))

    def put(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        ids = request.data.get('student_ids')
        if not isinstance(ids, list):
            raise ValidationError({'student_ids': _("O'quvchilar ro'yxatini yuboring (bo'sh ro'yxat — hammaga).")})
        try:
            ids = [str(uuid.UUID(str(i))) for i in ids]
        except ValueError:
            raise ValidationError({'student_ids': _("Noto'g'ri o'quvchi identifikatori.")})
        newly = services.set_audience(teacher=request.user, quiz=quiz, student_ids=ids)
        services.notify_newly_assigned(quiz, newly)
        return Response(self._payload(request, quiz))


class QuizDetailView(APIView):
    def get_permissions(self):
        perm = 'quiz.view' if self.request.method == 'GET' else 'quiz.create'
        return [RequirePerm(perm)()]

    def get(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        context = {'request': request}
        serializer = QuizDetailSerializer if request.user.role in _STAFF_ROLES else QuizTakeSerializer
        data = dict(serializer(quiz, context=context).data)
        data['group_avg_percentage'] = services.group_avg_percentage(quiz)
        return Response(data)

    def patch(self, request, pk):
        """Faqat metadata (mavzu/nom/tavsif/muddat/ochilish vaqti) — savollar
        bu orqali o'zgartirilmaydi."""
        quiz = _get_quiz(request.user, pk)
        serializer = QuizUpdateSerializer(
            quiz, data=request.data, partial=True, context={'draft': quiz.status == Quiz.Status.DRAFT, 'request': request},
        )
        serializer.is_valid(raise_exception=True)
        quiz = services.update_quiz(teacher=request.user, quiz=quiz, **serializer.validated_data)
        return Response(QuizDetailSerializer(quiz, context={'request': request}).data)

    def delete(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        services.delete_quiz(teacher=request.user, quiz=quiz)
        return Response(status=status.HTTP_204_NO_CONTENT)


class QuizAssignView(APIView):
    """`POST /quizzes/{id}/assign/` — testni guruhga NUSXALAB berish (201 + yangi test). Asl test bankda/eski guruhda
    o'zgarishsiz qoladi; bitta testni bir nechta guruhga berish mumkin. Nusxada `source_quiz_id` — asl test."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        serializer = QuizAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        copy = services.assign_copy(teacher=request.user, quiz=quiz, **serializer.validated_data)
        return Response(QuizDetailSerializer(copy, context={'request': request}).data, status=status.HTTP_201_CREATED)


class QuizGroupAudioView(APIView):
    """Guruhga audio yuklash (IELTS Listening): `POST` multipart `file` — mavjud
    audio almashtiriladi; `DELETE` — audioni olib tashlaydi. Faqat test egasi."""

    parser_classes = [MultiPartParser, FormParser]

    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def post(self, request, pk, group_id):
        quiz = _get_quiz(request.user, pk)
        upload = request.FILES.get('file')
        if upload is None:
            raise ValidationError({'file': _('Audio fayl yuboring.')})
        group = services.set_group_audio(teacher=request.user, quiz=quiz, group_id=group_id, upload=upload)
        return Response(GroupReadSerializer(group, context={'request': request}).data)

    def delete(self, request, pk, group_id):
        quiz = _get_quiz(request.user, pk)
        services.remove_group_audio(teacher=request.user, quiz=quiz, group_id=group_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class QuizPublishView(APIView):
    """Qoralamani e'lon qiladi — barcha savolda to'g'ri javob belgilangan bo'lishi shart."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def post(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        quiz = services.publish_quiz(teacher=request.user, quiz=quiz)
        return Response(QuizDetailSerializer(quiz, context={'request': request}).data)


class QuizStartView(APIView):
    """`POST /quizzes/<id>/start/` — o'quvchi testni boshlaydi: taymer serverda hisoblanadi. Javob: `{started_at, ends_at,
    time_limit_minutes, attempts_used, attempts_left, question_count}`. Qayta chaqirilsa shu faol seansni qaytaradi."""

    def get_permissions(self):
        return [RequirePerm('quiz.attempt')()]

    def post(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        return Response(services.start_quiz(student=request.user, quiz=quiz))


class QuizAttemptListCreateView(APIView):
    def get_permissions(self):
        perm = 'quiz.attempt' if self.request.method == 'POST' else 'quiz.view'
        return [RequirePerm(perm)()]

    def get(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        answers = AnswerResponse.objects.filter(attempt=OuterRef('pk')).exclude(question__type=Question.Type.ESSAY)
        attempts = selectors.attempts_for(request.user, quiz).annotate(
            attempt_no=Window(RowNumber(), partition_by=[F('student_id')], order_by=F('created_at').asc()),
            question_n=Coalesce(Subquery(
                answers.order_by().values('attempt').annotate(c=Count('pk')).values('c')[:1], output_field=IntegerField(),
            ), 0),
            correct_n=Coalesce(Subquery(
                answers.filter(is_correct=True).order_by().values('attempt').annotate(c=Count('pk')).values('c')[:1],
                output_field=IntegerField(),
            ), 0),
        )
        with_answers = request.user.role not in _STAFF_ROLES or request.query_params.get('include') == 'answers'
        if with_answers:
            attempts = attempts.prefetch_related(Prefetch('answers', queryset=AnswerResponse.objects.select_related('question')))
        return Response(AttemptListSerializer(attempts, many=True, context={'request': request, 'with_answers': with_answers}).data)

    def post(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        serializer = AttemptSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attempt = services.submit_attempt(
            student=request.user, quiz=quiz, answers=serializer.validated_data['answers'],
            duration_seconds=serializer.validated_data.get('duration_seconds'),
        )
        return Response(AttemptResultSerializer(attempt).data, status=status.HTTP_201_CREATED)


class QuizBankGenerateView(APIView):
    """O'qituvchi: savollar bankidan test yig'ish (AI'siz) — `POST {topic, count?, course?, title?}` -> qoralama test (201)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request):
        from apps.lessons.models import Course

        course = None
        if request.data.get('course'):
            try:
                course = Course.objects.get(pk=request.data['course'], teacher=request.user)
            except (Course.DoesNotExist, ValueError, TypeError):
                raise NotFound(_('Guruh topilmadi.'))
        quiz = services.build_from_bank(
            teacher=request.user, topic=request.data.get('topic'), count=request.data.get('count') or 10, course=course,
            title=request.data.get('title') or '',
        )
        return Response(QuizDetailSerializer(quiz, context={'request': request}).data, status=status.HTTP_201_CREATED)


class StudentAiExplainView(APIView):
    """O'quvchi: `{question, wrong_answer?, correct_answer?, language?}` -> `{explanation, tip, used, limit}`."""

    def get_permissions(self):
        return [RequirePerm('quiz.attempt')()]

    def post(self, request):
        from . import student_ai

        return Response(student_ai.explain(
            request.user, question=request.data.get('question'), wrong_answer=request.data.get('wrong_answer') or '',
            correct_answer=request.data.get('correct_answer') or '', language=request.data.get('language') or '',
        ))


class StudentAiPracticeView(APIView):
    """O'quvchi: `{topic, count?, material?, language?}` -> `{questions: [{text, options, correct_index, explanation}], used, limit}`."""

    def get_permissions(self):
        return [RequirePerm('quiz.attempt')()]

    def post(self, request):
        from . import student_ai

        return Response(student_ai.practice(
            request.user, topic=request.data.get('topic'), count=request.data.get('count') or 5,
            material=request.data.get('material') or '', language=request.data.get('language') or '',
        ))


class QuizDraftView(APIView):
    """O'quvchi: tugallanmagan javoblar — `GET` / `PUT {answers, elapsed_seconds}` / `DELETE`."""

    def get_permissions(self):
        return [RequirePerm('quiz.attempt')()]

    def get(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        draft = QuizDraft.objects.filter(quiz=quiz, student=request.user).first()
        if draft is None:
            return Response({'answers': [], 'elapsed_seconds': 0, 'updated_at': None})
        return Response({'answers': draft.answers, 'elapsed_seconds': draft.elapsed_seconds, 'updated_at': draft.updated_at})

    def put(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        answers = request.data.get('answers')
        if not isinstance(answers, list) or len(answers) > 500:
            raise ValidationError({'answers': _("`answers` ro'yxat bo'lishi kerak (ko'pi bilan 500 ta).")})
        try:
            elapsed = min(max(0, int(request.data.get('elapsed_seconds') or 0)), 7 * 24 * 3600)
        except (TypeError, ValueError, OverflowError):
            raise ValidationError({'elapsed_seconds': _("Son bo'lishi kerak.")}) from None
        draft, _created = QuizDraft.objects.update_or_create(
            quiz=quiz, student=request.user, defaults={'answers': answers, 'elapsed_seconds': elapsed},
        )
        return Response({'answers': draft.answers, 'elapsed_seconds': draft.elapsed_seconds, 'updated_at': draft.updated_at})

    def delete(self, request, pk):
        QuizDraft.objects.filter(quiz=_get_quiz(request.user, pk), student=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class QuizShareResultsView(APIView):
    """O'qituvchi: natijalarni guruh chatiga yuboradi (`{to: "group_chat"}`, ixtiyoriy `parents: true` — ota-onalarga bildirishnoma)."""

    def get_permissions(self):
        return [RequirePerm('quiz.create')()]

    def post(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        return Response(services.share_results(
            teacher=request.user, quiz=quiz, to=request.data.get('to') or 'group_chat', parents=bool(request.data.get('parents')),
        ))


class QuizStatsView(APIView):
    """O'qituvchi: savollar bo'yicha statistika — `[{question_id, order, label, wrong_rate, attempts_count}]`,
    eng ko'p xato qilinganlari birinchi (`wrong_rate` — foiz). Insho savollari kirmaydi."""

    def get_permissions(self):
        return [RequirePerm('quiz.view')()]

    def get(self, request, pk):
        quiz = _get_quiz(request.user, pk)
        if request.user.role not in (*_STAFF_ROLES, User.Role.STUDENT):
            raise PermissionDenied(_("Savollar statistikasi faqat o'qituvchi va o'quvchiga."))
        questions = list(quiz.questions.exclude(type=Question.Type.ESSAY).order_by('order', 'created_at'))
        seen = None
        if request.user.role == User.Role.STUDENT:  # savol matnini testdan oldin (yoki o'ziga tushmaganini) ko'rib bo'lmasin
            seen = set(AnswerResponse.objects.filter(attempt__quiz=quiz, attempt__student=request.user).values_list('question_id', flat=True))
        rows = {
            row['question']: row for row in AnswerResponse.objects.filter(attempt__quiz=quiz).values('question').annotate(
                total=Count('pk'), wrong=Count('pk', filter=Q(is_correct=False)),
            )
        }
        result = []
        for position, question in enumerate(questions, 1):
            row = rows.get(question.id)
            if not row or not row['total'] or (seen is not None and question.id not in seen):
                continue
            label = ' '.join(question.text.split())
            result.append({
                'question_id': str(question.id), 'order': position,
                'label': label if len(label) <= 80 else label[:79] + '…',
                'wrong_rate': round(row['wrong'] * 100 / row['total']), 'attempts_count': row['total'],
            })
        result.sort(key=lambda item: (-item['wrong_rate'], item['order']))
        return Response(result)


class QuizMiniTestView(APIView):
    """AI: xato qilingan savollar bo'yicha mini-test (`POST {quiz_id, wrong_question_ids}`) — odatdagi AI ish (202),
    natija qoralama test bo'ladi (`GET /quizzes/ai-generate/{id}/`)."""

    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_permissions(self):
        return [RequirePerm('quiz.create')(), TestCreationAllowed()]

    def post(self, request):
        if not _is_uuid(request.data.get('quiz_id')):
            raise ValidationError({'quiz_id': _("Test id'si kerak.")})
        quiz = _get_quiz(request.user, request.data.get('quiz_id'))
        if not services._is_owner(quiz, request.user):
            raise PermissionDenied(_('Bu test sizga tegishli emas.'))
        raw = request.data.get('wrong_question_ids')
        if not isinstance(raw, list) or not 1 <= len(raw) <= 30:
            raise ValidationError({'wrong_question_ids': _("1 tadan 30 tagacha savol id'si ro'yxati kerak.")})
        questions = list(quiz.questions.filter(pk__in=[str(i) for i in raw if _is_uuid(i)]).prefetch_related('options'))
        if not questions:
            raise ValidationError({'wrong_question_ids': _("Bu testda bunday savol topilmadi.")})
        material = ai_jobs.mini_test_material(quiz, questions)
        name = services.display_name(quiz.title, quiz.topic)
        job = ai_jobs.create_job(
            teacher=request.user, uploads=[], course=quiz.course, subject='',
            topic=f"{name}: xato qilingan mavzular"[:200], title=services.free_name(request.user, f'{name} — mini-test'),
            question_count=min(20, max(5, len(questions) * 2)), material_text_value=material,
        )
        return Response(AiQuizJobSerializer(job).data, status=status.HTTP_202_ACCEPTED)


def _is_uuid(value) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False
