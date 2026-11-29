from django.urls import path

from . import views

urlpatterns = [
    path('tickets/', views.TicketListCreateView.as_view(), name='support-tickets'),
    path('tickets/<uuid:pk>/', views.TicketDetailView.as_view(), name='support-ticket'),
    path('tickets/<uuid:pk>/reply/', views.TicketReplyView.as_view(), name='support-ticket-reply'),
    path('tickets/<uuid:pk>/close/', views.TicketCloseView.as_view(), name='support-ticket-close'),
    path('tickets/<uuid:pk>/rate/', views.TicketRateView.as_view(), name='support-ticket-rate'),
    path('attachments/<uuid:pk>/', views.AttachmentView.as_view(), name='support-attachment'),
]
