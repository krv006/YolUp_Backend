from django.urls import path

from . import views

urlpatterns = [
    path('dashboard/summary/', views.DashboardSummaryView.as_view(), name='analytics-dashboard-summary'),
    path('dashboard/trends/', views.DashboardTrendsView.as_view(), name='analytics-dashboard-trends'),
    path('me/', views.MyAnalyticsView.as_view(), name='analytics-me'),
    path('child/<uuid:student_id>/summary/', views.ChildSummaryView.as_view(), name='analytics-child-summary'),
    path('child/<uuid:student_id>/scores/', views.ChildScoresView.as_view(), name='analytics-child-scores'),
    path('child/<uuid:student_id>/rank/', views.ChildRankView.as_view(), name='analytics-child-rank'),
    path('children/summary/', views.ChildrenSummaryView.as_view(), name='analytics-children-summary'),
    path('teacher/overview/', views.TeacherAnalyticsOverviewView.as_view(), name='analytics-teacher-overview'),
    path('teacher/courses/<uuid:course_id>/', views.TeacherAnalyticsCourseView.as_view(), name='analytics-teacher-course'),
    path('teacher/students/<uuid:student_id>/', views.TeacherAnalyticsStudentView.as_view(), name='analytics-teacher-student'),
    path('me/trends/', views.MyTrendsView.as_view(), name='analytics-me-trends'),
]
