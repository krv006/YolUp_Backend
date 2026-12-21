from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import consent
from apps.accounts.models import User
from apps.core.permissions import RequirePerm

from . import child, dashboard, selectors, teacher


class DashboardSummaryView(APIView):
    """Joriy holat: faol o'quvchi/o'qituvchi/kurs, davomat, reyting, top ro'yxatlar."""

    permission_classes = [RequirePerm('audit.view')]

    def get(self, request):
        return Response(selectors.dashboard_summary())


class DashboardTrendsView(APIView):
    """`?period=day|week|month|year` — kesim bo'yicha vaqt qatorlari."""

    permission_classes = [RequirePerm('audit.view')]

    def get(self, request):
        period = request.query_params.get('period', 'month')
        if period not in selectors.PERIOD_BUCKET_COUNTS:
            raise ValidationError({'period': _("Noto'g'ri davr — day/week/month/year bo'lishi kerak.")})
        return Response(selectors.dashboard_trends(period))


class TeacherDashboardView(APIView):
    """O'qituvchi bosh sahifasi: to'rtta ko'rsatkich bitta javobda (`/dashboard/teacher/`)."""

    permission_classes = [RequirePerm('stats.view_own')]

    def get(self, request):
        if request.user.role != User.Role.TEACHER:
            raise PermissionDenied(_("Faqat o'qituvchi uchun."))
        return Response(dashboard.teacher_overview(request.user))


class ActivityView(APIView):
    """"So'nggi faollik": `?limit=10` (ko'pi bilan 50) — `[{id, category, title, body, link_type, link_id, created_at}]`."""

    def get(self, request):
        return Response(dashboard.recent_activity(request.user, request.query_params.get('limit')))


class MyTrendsView(APIView):
    """O'qituvchining o'z kurslari bo'yicha vaqt qatori (`?period=day|week|month|year`, standart `week`)."""

    permission_classes = [RequirePerm('stats.view_own')]

    def get(self, request):
        if request.user.role not in (User.Role.TEACHER, User.Role.STUDENT):
            raise PermissionDenied(_("Faqat o'qituvchi va o'quvchi uchun."))
        period = request.query_params.get('period', 'week')
        if period not in selectors.PERIOD_BUCKET_COUNTS:
            raise ValidationError({'period': _("Noto'g'ri davr — day/week/month/year bo'lishi kerak.")})
        if request.user.role == User.Role.STUDENT:
            return Response(selectors.student_trends(request.user, period))
        return Response(selectors.teacher_trends(request.user, period))


class MyAnalyticsView(APIView):
    """Workspace > Tahlil — shaxsiy statistika. O'quvchi uchun test natijalari
    tarixi, o'qituvchi uchun umumiy ko'rsatkichlar + kurslar orasidagi
    solishtiruv (rol bo'yicha `RequirePerm('stats.view_own')` cheklaydi,
    hozircha faqat TEACHER va STUDENT rolida bor)."""

    permission_classes = [RequirePerm('stats.view_own')]

    def get(self, request):
        if request.user.role == User.Role.STUDENT:
            return Response(selectors.student_own_stats(request.user))
        return Response(selectors.teacher_own_stats(request.user))


class _TeacherAnalyticsView(APIView):
    permission_classes = [RequirePerm('stats.view_own')]

    def range_key(self, request) -> str:
        """O'qituvchi ekanini va `?range=7d|30d|90d|all` (standart `30d`) ni tekshiradi."""
        if request.user.role != User.Role.TEACHER:
            raise PermissionDenied(_("Faqat o'qituvchi uchun."))
        key = request.query_params.get('range') or '30d'
        if key not in teacher.RANGES:
            raise ValidationError({'range': _("Noto'g'ri davr: 7d, 30d, 90d yoki all bo'lishi kerak.")})
        return key


class TeacherAnalyticsOverviewView(_TeacherAnalyticsView):
    """GET /analytics/teacher/overview/?range= — hamma guruhlar: jami, dinamika, solishtiruv, e'tibor kerak o'quvchilar."""

    def get(self, request):
        return Response(teacher.overview(request.user, self.range_key(request)))


class TeacherAnalyticsCourseView(_TeacherAnalyticsView):
    """GET /analytics/teacher/courses/<id>/?range= — bitta guruh: o'quvchilar, darslar, vazifalar, testlar, qiyin savollar."""

    def get(self, request, course_id):
        return Response(teacher.course_detail(request.user, course_id, self.range_key(request)))


class TeacherAnalyticsStudentView(_TeacherAnalyticsView):
    """GET /analytics/teacher/students/<id>/?range=&course= — bitta o'quvchi (faqat o'z guruhlari bo'yicha)."""

    def get(self, request, student_id):
        key, course = self.range_key(request), request.query_params.get('course')
        return Response(teacher.student_detail(
            request.user, student_id, key, course_id=consent.as_uuid(course, 'course') if course else None,
        ))


class ChildSummaryView(APIView):
    """GET /analytics/child/<student_id>/summary/ — ota-ona uchun farzand kartochkalari (davomat, ball, vazifalar, "darsda"
    vaqti) va 6 haftalik ball dinamikasi. Faqat tasdiqlangan farzand; `analytics` roziligi o'chiq bo'lsa 403 `consent_required`."""

    permission_classes = [RequirePerm('link.view')]

    def get(self, request, student_id):
        return Response(child.child_summary(viewer=request.user, student_id=student_id))


class ChildScoresView(APIView):
    """GET /analytics/child/<student_id>/scores/?range=8w|6m|all — ball tarixi (uy vazifasi + test + mock imtihon, 10 ballik)
    va davrlar bo'yicha o'rtachalar. `analytics` roziligi o'chiq bo'lsa 403 `consent_required`."""

    permission_classes = [RequirePerm('link.view')]

    def get(self, request, student_id):
        return Response(child.child_scores(
            viewer=request.user, student_id=student_id, range_key=request.query_params.get('range', '8w'),
        ))


class ChildRankView(APIView):
    """GET /analytics/child/<student_id>/rank/?course=<uuid>&month=YYYY-MM — farzandning guruhdagi o'rni (rank, total,
    top_percent, percentile, delta)."""

    permission_classes = [RequirePerm('link.view')]

    def get(self, request, student_id):
        course_id = request.query_params.get('course')
        if not course_id:
            raise ValidationError({'course': _('Kurs majburiy.')})
        return Response(child.child_rank(
            viewer=request.user, student_id=student_id, course_id=consent.as_uuid(course_id, 'course'),
            month=request.query_params.get('month'),
        ))


class ChildrenSummaryView(APIView):
    """GET /analytics/children/summary/?period=week|month — barcha farzandlar kesimidagi statistika bitta javobda."""

    permission_classes = [RequirePerm('link.view')]

    def get(self, request):
        period = request.query_params.get('period', 'month')
        if period not in ('week', 'month'):
            raise ValidationError({'period': _("week yoki month bo'lishi kerak.")})
        return Response(child.children_summary(viewer=request.user, period=period))
