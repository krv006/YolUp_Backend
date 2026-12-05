import logging

from django.core.cache import cache
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    """GET /api/health/ — LB/monitoring uchun: DB va cache holati."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request):
        db_ok = cache_ok = True
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
        except Exception:  # noqa: BLE001
            logging.getLogger('apps').exception('health: baza javob bermadi')
            db_ok = False
        try:
            cache.set('health', '1', 5)
            cache_ok = cache.get('health') == '1'
        except Exception:  # noqa: BLE001
            logging.getLogger('apps').exception('health: cache javob bermadi')
            cache_ok = False
        status_code = 200 if (db_ok and cache_ok) else 503
        return Response(
            {'status': 'ok' if status_code == 200 else 'degraded', 'db': db_ok, 'cache': cache_ok},
            status=status_code,
        )


@never_cache
def copy_code_page(request):
    """GET /api/copy-code/#<kod> — tasdiqlash kodi xatidagi "Nusxalash" tugmasi ochadigan sahifa: kodni buferga o'zi nusxalaydi.
    Kod havolaning `#` qismida — u serverga umuman kelmaydi (loglarda qolmaydi), shuning uchun sahifa hech qanday ma'lumot saqlamaydi.
    Email ichida JavaScript ishlamaydi, shuning uchun haqiqiy nusxalash faqat shu sahifa orqali bo'ladi."""
    response = render(request, 'emails/copy_code.html')
    response['Referrer-Policy'] = 'no-referrer'
    response['X-Robots-Tag'] = 'noindex, nofollow'
    return response
