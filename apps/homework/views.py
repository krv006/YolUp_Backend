"""Homework views — yupqa qatlam (board uslubi)."""
import json

from django.http import FileResponse
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework import status as http_status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.parsers import JSONParser
from apps.core.permissions import RequirePerm, user_has_perm
from apps.core.limits import limited_text
from apps.core.streaming import with_range
from apps.core.uploads import open_stored

from . import board, services


def _json_field(value):
    """Multipart'da murakkab maydonlar (`questions`, `answers`) JSON matn bo'lib keladi; JSON so'rovda allaqachon ro'yxat."""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except ValueError:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({'detail': "JSON noto'g'ri."}) from None
    return value


class AssignmentListCreateView(APIView):
    """GET ?course=<id> — kurs vazifalari (`?course=` berilmasa — hamma kurslarniki bitta ro'yxatda); POST — yangi vazifa (o'qituvchi).

    POST multipart yoki JSON qabul qiladi: rich matn (body) + ixtiyoriy
    biriktirilgan fayl (attachment: Word/PDF/rasm).
    """

    permission_classes = [RequirePerm('homework.view')]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        if request.query_params.get('bank') in ('1', 'true', 'yes'):  # vazifalar bazasi (guruhsiz vazifalar) — faqat o'qituvchi
            if not user_has_perm(request.user, 'homework.assign'):
                return Response({'detail': "Vazifalar bazasi faqat o'qituvchi uchun."}, status=403)
            return Response(services.list_bank(user=request.user))
        student = request.query_params.get('student')
        if student and request.user.role == 'parent':  # ota-ona: `?student=<farzand>` — farzandning hamma kurslari vazifalari
            return Response(services.list_child_assignments(
                parent=request.user, student_id=student, course_id=request.query_params.get('course'),
            ))
        return Response(services.list_assignments(
            user=request.user, course_id=request.query_params.get('course'),
            status=request.query_params.get('status'),
        ))

    def post(self, request):
        if not user_has_perm(request.user, 'homework.assign'):
            return Response({'detail': "Vazifa berish faqat o'qituvchi uchun."}, status=403)
        data = services.create_assignment(
            teacher=request.user,
            course_id=request.data.get('course_id'),
            title=request.data.get('title') or '',
            description=request.data.get('description') or '',
            body=request.data.get('body') or '',
            due_at=request.data.get('due_at') or None,
            skill_key=request.data.get('skill_key') or '',
            lesson_id=request.data.get('lesson_id') or None,
            extra_instructions=request.data.get('extra_instructions') or '',
            attachment=request.FILES.get('attachment'),
            voice=request.FILES.get('voice'),
            voice_duration_ms=request.data.get('voice_duration_ms'),
            status=request.data.get('status') or 'active',
            announce_in_chat=request.data.get('announce_in_chat'),
            allow_late=request.data.get('allow_late'),
            ai_check=request.data.get('ai_check'),
            grading=request.data.get('grading') or 'five',
            max_score=request.data.get('max_score'),
            questions=_json_field(request.data.get('questions')),
            google_form_url=request.data.get('google_form_url') or '',
        )
        return Response(data, status=201)


class AssignmentDetailView(APIView):
    permission_classes = [RequirePerm('homework.view')]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, assignment_id):
        return Response(services.get_assignment(user=request.user, assignment_id=assignment_id))

    def patch(self, request, assignment_id):
        """Vazifani tahrirlash — faqat yuborilgan maydonlar o'zgaradi
        (masalan faqat `due_at`, boshqa hech narsaga tegilmaydi)."""
        if not user_has_perm(request.user, 'homework.assign'):
            return Response({'detail': "Tahrirlash faqat o'qituvchi uchun."}, status=403)

        kwargs = {}
        for field in (
            'title', 'description', 'body', 'due_at', 'skill_key', 'lesson_id', 'extra_instructions',
            'status', 'announce_in_chat', 'allow_late', 'ai_check', 'grading', 'max_score', 'google_form_url',
        ):
            if field in request.data:
                kwargs[field] = request.data.get(field)
        if 'attachment' in request.FILES:
            kwargs['attachment'] = request.FILES.get('attachment')
        if 'voice' in request.FILES:
            kwargs['voice'] = request.FILES.get('voice')
            if 'voice_duration_ms' in request.data:
                kwargs['voice_duration_ms'] = request.data.get('voice_duration_ms')
        if 'remove_voice' in request.data:
            kwargs['remove_voice'] = request.data.get('remove_voice')
        if 'questions' in request.data:
            kwargs['questions'] = _json_field(request.data.get('questions'))

        data = services.update_assignment(teacher=request.user, assignment_id=assignment_id, **kwargs)
        return Response(data)

    def delete(self, request, assignment_id):
        if not user_has_perm(request.user, 'homework.assign'):
            return Response({'detail': "O'chirish faqat o'qituvchi uchun."}, status=403)
        services.delete_assignment(teacher=request.user, assignment_id=assignment_id)
        return Response(status=204)


class AssignmentAssignView(APIView):
    """Bazadagi vazifani guruh(lar)ga va/yoki alohida o'quvchilarga berish:
    `POST {targets?: [{course_id, student_ids?}], course_ids?: [], student_ids?: [], due_at?, allow_late?, announce_in_chat?}`
    -> `201 {count, assignments}`. `targets` berilsa har guruh uchun aniq o'quvchilar ro'yxati (bo'sh = butun guruh)."""

    permission_classes = [RequirePerm('homework.assign')]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def post(self, request, assignment_id):
        data = services.assign_from_bank(
            teacher=request.user, assignment_id=assignment_id,
            course_ids=_json_field(request.data.get('course_ids')), student_ids=_json_field(request.data.get('student_ids')),
            due_at=request.data.get('due_at') or None, allow_late=request.data.get('allow_late'),
            announce_in_chat=request.data.get('announce_in_chat'),
            targets=_json_field(request.data.get('targets')) if 'targets' in request.data else None,
        )
        return Response(data, status=201)


class AssignmentAudienceView(APIView):
    """Vazifa guruhning kimlariga berilgan: `GET`; `PUT {student_ids: [...]}` — faqat shularga (bo'sh ro'yxat — hammaga)."""

    permission_classes = [RequirePerm('homework.assign')]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request, assignment_id):
        return Response(services.assignment_audience(teacher=request.user, assignment_id=assignment_id))

    def put(self, request, assignment_id):
        ids = request.data.get('student_ids')
        if ids is None:
            raise ValidationError({'student_ids': "O'quvchilar ro'yxatini yuboring (bo'sh ro'yxat — hammaga)."})
        return Response(services.set_assignment_audience(
            teacher=request.user, assignment_id=assignment_id, student_ids=_json_field(ids) or [],
        ))


class AssignmentFileView(APIView):
    """O'qituvchi biriktirgan vazifa faylini yuklab olish."""

    permission_classes = [RequirePerm('homework.view')]

    def get(self, request, assignment_id):
        path, name = services.assignment_file(user=request.user, assignment_id=assignment_id)
        return with_range(request, FileResponse(open_stored(path), as_attachment=True, filename=name))


class AssignmentVoiceView(APIView):
    """O'qituvchining ovozli izohi (himoyalangan: token bilan, vazifa fayli bilan bir xil ruxsat)."""

    permission_classes = [RequirePerm('homework.view')]

    def get(self, request, assignment_id):
        path, mime = services.assignment_voice(user=request.user, assignment_id=assignment_id)
        return with_range(request, FileResponse(open_stored(path), content_type=mime))


class SubmissionDraftView(APIView):
    """O'quvchi: topshirish qoralamasi (izoh) — `GET` / `PUT {comment}` / `DELETE`."""

    permission_classes = [RequirePerm('homework.submit')]

    def _get(self, request, assignment_id):
        from .models import SubmissionDraft

        services.ensure_can_draft(student=request.user, assignment_id=assignment_id)
        return SubmissionDraft.objects.filter(assignment_id=assignment_id, student=request.user).first()

    def get(self, request, assignment_id):
        draft = self._get(request, assignment_id)
        return Response({'comment': draft.comment if draft else '', 'updated_at': draft.updated_at if draft else None})

    def put(self, request, assignment_id):
        from .models import SubmissionDraft

        self._get(request, assignment_id)
        draft, _created = SubmissionDraft.objects.update_or_create(
            assignment_id=assignment_id, student=request.user, defaults={'comment': limited_text(request.data.get('comment'), 'comment', services.MAX_SUBMISSION_COMMENT)},
        )
        return Response({'comment': draft.comment, 'updated_at': draft.updated_at})

    def delete(self, request, assignment_id):
        draft = self._get(request, assignment_id)
        if draft:
            draft.delete()
        return Response(status=204)


class SubmitView(APIView):
    """O'quvchi faylini yuklaydi — topshiriq o'qituvchiga baholash uchun tushadi."""

    permission_classes = [RequirePerm('homework.submit')]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, assignment_id):
        # Bitta `file` yoki bir nechta `files` (jami 5 tagacha); `comment` — o'quvchi izohi
        uploads = [*request.FILES.getlist('file'), *request.FILES.getlist('files'), *request.FILES.getlist('files[]')]
        data = services.submit(
            student=request.user,
            assignment_id=assignment_id,
            upload=uploads[0] if uploads else None,
            extra_uploads=uploads[1:],
            comment=request.data.get('comment') or '',
            answers=_json_field(request.data.get('answers')),  # savolli vazifa: [{question_id, answer}] (JSON yoki multipart'da JSON matn)
        )
        return Response(data, status=201)


class HomeworkBoardView(APIView):
    """O'quvchining shu vazifa uchun shaxsiy doskasi: GET — holat, PUT — avtosaqlash."""

    permission_classes = [RequirePerm('homework.submit')]

    def get(self, request, assignment_id):
        return Response(board.get_board(student=request.user, assignment_id=assignment_id))

    def put(self, request, assignment_id):
        return Response(board.save_board(
            student=request.user, assignment_id=assignment_id, sheets=request.data.get('sheets')))


class HomeworkBoardSubmitView(APIView):
    """Doskani PDF qilib topshiradi (fayl yuklash bilan bir xil topshiriq yaratiladi)."""

    permission_classes = [RequirePerm('homework.submit')]

    def post(self, request, assignment_id):
        return Response(board.submit_board(student=request.user, assignment_id=assignment_id), status=201)


class SubmissionDetailView(APIView):
    """GET — topshiriq va (o'qituvchi tasdiqlagach) natija."""

    permission_classes = [RequirePerm('homework.view')]

    def get(self, request, submission_id):
        return Response(services.get_submission(user=request.user, submission_id=submission_id))


class SubmissionFileView(APIView):
    """Yuklangan faylni ko'rish/yuklab olish (faqat aloqador foydalanuvchilar)."""

    permission_classes = [RequirePerm('homework.view')]

    def get(self, request, submission_id):
        path, name = services.submission_file(
            user=request.user, submission_id=submission_id, index=request.query_params.get('index'),
        )
        return with_range(request, FileResponse(open_stored(path), as_attachment=True, filename=name))


class RecheckView(APIView):
    """AI tekshiruv olib tashlangan — eski mijozlar uchun faqat tushunarli xato qaytaradi."""

    permission_classes = [RequirePerm('homework.assign')]

    def post(self, request, submission_id):
        return Response(services.recheck(user=request.user, submission_id=submission_id))


class SubmissionReviewView(APIView):
    """O'qituvchi topshiriqni baholaydi: `grade` (1-5, shart; eski mijozlar `overall_score` 0-100 yuborsa
    5 ballikka o'tkaziladi), ixtiyoriy `result` va `teacher_comment`. Shundan keyingina o'quvchi natijani ko'radi."""

    permission_classes = [RequirePerm('homework.assign')]

    def post(self, request, submission_id):
        grade = request.data.get('grade')
        grade_value, label = None, ''
        if isinstance(grade, (int, float)) and not isinstance(grade, bool):
            grade_value = grade
        elif isinstance(grade, str) and grade.strip():
            try:
                grade_value = float(grade.replace(',', '.'))
            except ValueError:
                label = grade  # eski usul: matnli baho yorlig'i ("A'lo")
        data = services.review_submission(
            teacher=request.user,
            submission_id=submission_id,
            overall_score=request.data.get('overall_score'),
            grade=label,
            result=request.data.get('result'),
            grade_value=grade_value if grade_value is not None else request.data.get('grade_value'),
            share_with_parent=request.data.get('share_with_parent'),
            teacher_comment=request.data.get('teacher_comment'),
            answer_scores=request.data.get('answer_scores'),
        )
        return Response(data)


class RequestResubmitView(APIView):
    """`{comment?}` — topshiriqni qayta topshirishga qaytaradi (o'quvchiga bildirishnoma)."""

    permission_classes = [RequirePerm('homework.assign')]

    def post(self, request, submission_id):
        services.request_resubmit(
            teacher=request.user, submission_id=submission_id, comment=request.data.get('comment') or '',
        )
        return Response({'ok': True})


class SubmissionResultView(APIView):
    """O'qituvchi AI yozgan izohlarni tahrirlaydi (`PATCH`): `{feedback?, questions?: [{question_number, analysis?,
    expected_solution?, correct_answer?, student_answer?, mistakes?, suggestions?}], summary?: {strengths?, weaknesses?,
    topics_to_review?, recommendations?}}`. Baho o'zgarmaydi — u `review/` orqali."""

    permission_classes = [RequirePerm('homework.assign')]

    def patch(self, request, submission_id):
        return Response(services.edit_result(
            teacher=request.user, submission_id=submission_id, feedback=request.data.get('feedback'),
            questions=request.data.get('questions'), summary=request.data.get('summary'),
        ))


class AskTeacherView(APIView):
    """"O'qituvchiga yozish": `{text}` — o'quvchi o'z topshirig'i bo'yicha o'qituvchining shaxsiy chatiga yozadi;
    xabarga vazifa avtomatik biriktiriladi. Javob: `{room_id, message}`."""

    permission_classes = [RequirePerm('homework.submit')]

    def post(self, request, submission_id):
        data = services.ask_teacher(
            student=request.user, submission_id=submission_id, text=request.data.get('text'), request=request,
        )
        return Response(data, status=http_status.HTTP_201_CREATED)


class RemindView(APIView):
    """Topshirmaganlarga eslatma -> `{notified: n}`."""

    permission_classes = [RequirePerm('homework.assign')]

    def post(self, request, assignment_id):
        return Response(services.remind_missing(
            teacher=request.user, assignment_id=assignment_id,
            message=request.data.get('message'), notify_parents=request.data.get('notify_parents'),
        ))


class AiStatsView(APIView):
    """Vazifalar sahifasi AI banneri: `?period=today|week|month` -> `{checked, pending_confirm}`."""

    permission_classes = [RequirePerm('homework.assign')]

    def get(self, request):
        return Response(services.ai_stats(teacher=request.user, period=request.query_params.get('period', 'today')))


class AiSummaryView(APIView):
    """Guruh bo'yicha AI xulosa -> `{summary, topics, recommendations}`."""

    permission_classes = [RequirePerm('homework.assign')]

    def post(self, request, assignment_id):
        return Response(services.ai_summary(teacher=request.user, assignment_id=assignment_id))


class AssignmentFocusView(APIView):
    """O'quvchi vazifa sahifasidan chiqib-kirishini belgilaydi (vaqt kuzatuvi)."""

    permission_classes = [RequirePerm('homework.submit')]

    def post(self, request, assignment_id):
        data = services.record_focus(
            student=request.user,
            assignment_id=assignment_id,
            kind=request.data.get('kind') or '',
        )
        return Response(data)


class ProgressReportView(APIView):
    """Uspevaemost: fan bo'yicha uy vazifasi bajarilish foizi + o'rtacha
    ball, va umumiy (barcha fanlar) yagona ko'rsatkich.

    O'quvchi — o'zinikini ko'radi (student_id shart emas).
    Ota-ona — ?student_id=<uuid> bilan, faqat APPROVED bog'langan bolasiniki.
    """

    permission_classes = [RequirePerm('homework.view')]

    def get(self, request):
        report = services.get_progress_report(
            user=request.user, student_id=request.query_params.get('student_id'),
        )
        return Response(report)


class RemindChildView(APIView):
    """POST /homework/assignments/<id>/remind-child/ `{student}` — ota-ona farzandga vazifani eslatadi (soatiga 1 marta)."""

    permission_classes = [RequirePerm('link.view')]

    def post(self, request, assignment_id):
        student = request.data.get('student')
        if not student:
            raise ValidationError({'student': _("O'quvchi majburiy.")})
        return Response(services.remind_child(
            parent=request.user, assignment_id=assignment_id, student_id=student, request=request,
        ))


class AssignmentImageView(APIView):
    """Vazifa matniga rasm yuklash: `POST` multipart `file` (PNG/JPG/WEBP/GIF, 5 MB gacha) → `{id, url}`.
    `url` muharrirda `<img src>` bo'lib qo'yiladi (matn saqlanganda manzil tekshiriladi, begona manzil o'chadi)."""

    permission_classes = [RequirePerm('homework.assign')]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        image = services.create_assignment_image(teacher=request.user, upload=request.FILES.get('file'))
        return Response(
            {'id': image.id, 'url': request.build_absolute_uri(image.file.url)}, status=http_status.HTTP_201_CREATED,
        )
