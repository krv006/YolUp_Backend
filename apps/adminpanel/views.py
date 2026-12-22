"""Admin panel API (`/api/admin/v1/...`): javob shakllari `BACKEND_API.md` dagi TypeScript tiplariga mos (camelCase)."""
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services as account_services
from apps.core.parsers import JSONParser
from apps.core.permissions import RequirePerm

from . import content, services


class AdminView(APIView):
    """Hamma admin panel endpointlari faqat admin/super_admin uchun."""

    permission_classes = [RequirePerm('user.manage')]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        services.set_request(request)  # rasm/fayl manzillari to'liq (`https://backend.../media/...`) bo'lishi uchun


def _int(request, name, default=None):
    try:
        return int(request.query_params.get(name, default))
    except (TypeError, ValueError):
        return default


# ── Sessiya ──
class MeView(AdminView):
    def get(self, request):
        return Response(content.current_admin(request.user))


class LogoutView(AdminView):
    def post(self, request):
        account_services.logout(user=request.user, refresh_token=request.data.get('refresh'), device_id=request.data.get('device_id'), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Dashboard ──
class DashboardSummaryView(AdminView):
    def get(self, request):
        return Response(content.dashboard_summary())


class DashboardTrendsView(AdminView):
    def get(self, request):
        return Response(content.dashboard_trends(request.query_params.get('period', 'month')))


# ── Tariflar ──
class PlansOverviewView(AdminView):
    def get(self, request):
        return Response(services.plans_overview())


class PlansUpdateView(AdminView):
    def put(self, request):
        services.update_plans(request.data, admin=request.user, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlanTeachersView(AdminView):
    def get(self, request, plan_id):
        return Response(services.plan_teachers(plan_id))


class TeacherSubscriptionView(AdminView):
    def get(self, request, teacher_id):
        return Response(services.teacher_detail(teacher_id))


class MovePlanView(AdminView):
    def post(self, request, teacher_id):
        return Response(services.move_plan(
            teacher_id=teacher_id, plan_id=request.data.get('planId'), months=request.data.get('months'), admin=request.user, request=request))


class ExtendSubscriptionView(AdminView):
    def post(self, request, teacher_id):
        return Response(services.extend_subscription(
            teacher_id=teacher_id, months=request.data.get('months'), admin=request.user, request=request))


class ExtendTrialView(AdminView):
    def post(self, request, teacher_id):
        return Response(services.extend_trial(teacher_id=teacher_id, days=request.data.get('days'), admin=request.user, request=request))


class DemoTeachersView(AdminView):
    def post(self, request):
        data, username, password = services.create_demo_teacher(data=request.data)
        sms_sent = None  # so'ralmagan
        if request.data.get('sendSms') is True:
            sms_sent = _send_credentials(data['phone'], username, password)
        # (2026-12-06) SMS ketmasa yoki so'ralmasa parol boshqa hech kimda qolmaydi: kirish ma'lumotlari faqat shu javobda,
        # bir marta (bazada faqat xeshi; log'ga yozilmaydi). SMS ketgan bo'lsa — `null`.
        credentials = None if sms_sent is True else {'username': username, 'password': password}
        response = Response({**data, 'smsSent': sms_sent, 'credentials': credentials}, status=status.HTTP_201_CREATED)
        response['Cache-Control'] = 'no-store'
        return response


def _send_credentials(phone: str, username: str, password: str) -> bool:
    """Kirish ma'lumotlarini SMS'da yuboradi (xato demo yaratishni to'xtatmasin). `False` — ketmadi: parol faqat SMS'da,
    shuning uchun panel buni adminga ko'rsatishi kerak."""
    import logging

    try:
        from apps.core import sms

        sms.send_sms(phone, f"YolUp: login {username}, parol {password}. Kirgach parolni almashtiring.")
    except Exception:  # noqa: BLE001
        logging.getLogger('apps').exception('demo o\'qituvchi SMS yuborilmadi')
        return False
    return True


class PaymentReminderView(AdminView):
    def post(self, request, teacher_id):
        content.send_payment_reminder(admin=request.user, teacher_id=teacher_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Bildirishnomalar ──
class NotificationsView(AdminView):
    def get(self, request):
        return Response(services.notification_feed(request.user))


class NotificationsReadView(AdminView):
    def post(self, request):
        services.mark_notifications_read(request.user, request.data.get('ids'))
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── O'qituvchilar ──
class RosterView(AdminView):
    def get(self, request):
        return Response(content.roster())


class TeacherStatsView(AdminView):
    def get(self, request, teacher_id):
        return Response(content.teacher_stats(teacher_id))


class ApproveApplicantView(AdminView):
    def post(self, request, applicant_id):
        return Response(content.approve_applicant(admin=request.user, applicant_id=applicant_id, request=request))


class RejectApplicantView(AdminView):
    def post(self, request, applicant_id):
        content.reject_applicant(admin=request.user, applicant_id=applicant_id, reason=request.data.get('reason'), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeacherPaymentsView(AdminView):
    def get(self, request, teacher_id):
        return Response(services.teacher_payments(teacher_id))


class TestCreationView(AdminView):
    def patch(self, request, teacher_id):
        return Response(content.set_test_creation(
            teacher_id=teacher_id, enabled=request.data.get('enabled'), admin=request.user, request=request))


# ── Tizim ──
class SystemHealthView(AdminView):
    def get(self, request):
        return Response(content.system_health())


class ServerHistoryView(AdminView):
    def get(self, request):
        return Response(content.server_history(_int(request, 'hours', 24)))


class RecordingsView(AdminView):
    def get(self, request):
        return Response(content.recordings(_int(request, 'limit', 20)))


class ClientHealthView(AdminView):
    def get(self, request):
        return Response(content.client_health_summary(_int(request, 'hours', 24)))


# ── Murojaatlar ──
class TicketsView(AdminView):
    def get(self, request):
        return Response(content.tickets())


class TicketReplyView(AdminView):
    """JSON `{text}` yoki multipart (`text` + `attachments` fayllar: rasm/PDF/ovozli xabar)."""

    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def post(self, request, pk):
        return Response(content.reply_ticket(admin=request.user, pk=pk, text=request.data.get('text'), files=request.FILES.getlist('attachments')))


class TicketCloseView(AdminView):
    def post(self, request, pk):
        return Response(content.close_ticket(pk=pk))


# ── Shikoyatlar ──
class ComplaintsView(AdminView):
    def get(self, request):
        return Response(content.complaints())


class ComplaintDecisionView(AdminView):
    action = ''

    def post(self, request, pk):
        return Response(content.decide_complaint(admin=request.user, pk=pk, action=self.action, request=request))


# ── E'lonlar ──
class AnnouncementsView(AdminView):
    def get(self, request):
        return Response(content.announcements())

    def post(self, request):
        data = content.send_announcement(admin=request.user, audience=request.data.get('audience'), text=request.data.get('text'),
                                       title=request.data.get('title'))
        return Response(data, status=status.HTTP_201_CREATED)


class AnnouncementReadersView(AdminView):
    def get(self, request, pk):
        return Response(content.announcement_readers(pk))


class RecipientsView(AdminView):
    def get(self, request):
        return Response(content.recipient_search(request.query_params.get('q', ''), request.query_params.get('role', '')))


class BadgesView(AdminView):
    def get(self, request):
        return Response(content.badges())
