from django.contrib import admin
from django.urls import include, path
from apps.core.api_docs import schema_view, swagger_view
from apps.core.batch import BatchView
from apps.core.views import HealthView, copy_code_page

# Admin panel sarlavhalari
admin.site.site_header = 'Fokus — Boshqaruv paneli'
admin.site.site_title = 'Fokus admin'
admin.site.index_title = "Platforma ma'lumotlari"

handler404 = 'apps.core.views.json_404'
handler500 = 'apps.core.views.json_500'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/', HealthView.as_view(), name='health'),
    path('api/copy-code/', copy_code_page, name='copy-code'),  # eski xatlardagi "Nusxalash" havolasi uchun (2026-12-06 dan yangi xatlarda yo'q)
    path('api/v1/batch/', BatchView.as_view(), name='batch'),  # bir nechta GET bitta so'rovda
    path('api/admin/v1/batch', BatchView.as_view(), name='admin-batch'),  # admin panel: bir nechta GET bitta so'rovda
    path('api/admin/v1/', include('apps.adminpanel.urls')),  # admin panel (stats-yolup)
    path('api/v1/auth/', include('apps.accounts.urls')),
    path('api/v1/admin/', include('apps.accounts.admin_urls')),
    path('api/v1/admin/', include('apps.chat.admin_urls')),
    path('api/v1/', include('apps.lessons.urls')),
    path('api/v1/live/', include('apps.live.urls')),
    path('api/v1/voice-rooms/', include('apps.voice.urls')),
    path('api/v1/exams/', include('apps.exams.urls')),
    path('api/v1/chat/', include('apps.chat.urls')),
    path('api/v1/board/', include('apps.board.urls')),
    path('api/v1/homework/', include('apps.homework.urls')),
    path('api/v1/quizzes/', include('apps.quizzes.urls')),
    path('api/v1/ai/student/', include('apps.quizzes.student_ai_urls')),
    path('api/v1/notifications/', include('apps.notifications.urls')),
    path('api/v1/analytics/', include('apps.analytics.urls')),
    path('api/v1/dashboard/', include('apps.analytics.dashboard_urls')),
    path('api/v1/monitoring/', include('apps.monitoring.urls')),
    path('api/v1/materials/', include('apps.materials.urls')),
    path('api/v1/support/', include('apps.support.urls')),
    path('api/v1/search/', include('apps.search.urls')),
    path('api/v1/help/', include('apps.support.help_urls')),
    path('api/schema/', schema_view, name='schema'),
    path('api/docs/', swagger_view, name='swagger-ui'),
]
