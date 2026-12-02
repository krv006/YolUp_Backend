from django.urls import path

from . import views

# /api/admin/v1/... — admin panel (stats-yolup)
urlpatterns = [
    path('me', views.MeView.as_view()),
    path('auth/logout', views.LogoutView.as_view()),
    path('dashboard/summary', views.DashboardSummaryView.as_view()),
    path('dashboard/trends', views.DashboardTrendsView.as_view()),
    path('plans/overview', views.PlansOverviewView.as_view()),
    path('plans', views.PlansUpdateView.as_view()),
    path('plans/<str:plan_id>/teachers', views.PlanTeachersView.as_view()),
    path('teachers/roster', views.RosterView.as_view()),
    path('teachers/<uuid:teacher_id>/subscription', views.TeacherSubscriptionView.as_view()),
    path('teachers/<uuid:teacher_id>/move-plan', views.MovePlanView.as_view()),
    path('teachers/<uuid:teacher_id>/extend-trial', views.ExtendTrialView.as_view()),
    path('teachers/<uuid:teacher_id>/extend-subscription', views.ExtendSubscriptionView.as_view()),
    path('teachers/<uuid:teacher_id>/payment-reminder', views.PaymentReminderView.as_view()),
    path('teachers/<uuid:teacher_id>/stats', views.TeacherStatsView.as_view()),
    path('teachers/<uuid:teacher_id>/test-creation', views.TestCreationView.as_view()),
    path('teacher-applicants/<uuid:applicant_id>/approve', views.ApproveApplicantView.as_view()),
    path('demo-teachers', views.DemoTeachersView.as_view()),
    path('notifications', views.NotificationsView.as_view()),
    path('notifications/read', views.NotificationsReadView.as_view()),
    path('system/health', views.SystemHealthView.as_view()),
    path('system/server-history', views.ServerHistoryView.as_view()),
    path('system/client-health', views.ClientHealthView.as_view()),
    path('support/tickets', views.TicketsView.as_view()),
    path('support/tickets/<uuid:pk>/replies', views.TicketReplyView.as_view()),
    path('support/tickets/<uuid:pk>/close', views.TicketCloseView.as_view()),
    path('complaints', views.ComplaintsView.as_view()),
    path('complaints/<uuid:pk>/approve', views.ComplaintDecisionView.as_view(action='approve')),
    path('complaints/<uuid:pk>/reject', views.ComplaintDecisionView.as_view(action='reject')),
    path('announcements', views.AnnouncementsView.as_view()),
    path('announcements/recipients', views.RecipientsView.as_view()),
    path('announcements/<uuid:pk>/readers', views.AnnouncementReadersView.as_view()),
    path('badges', views.BadgesView.as_view()),
]
