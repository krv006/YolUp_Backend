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


def _api_error(request, status, code, message, fallback):
    from django.http import JsonResponse

    if request.path.startswith('/api/'):
        return JsonResponse({'success': False, 'error': {'code': code, 'message': str(message), 'details': None}}, status=status)
    return fallback(request)


def json_404(request, exception=None):
    from django.utils.translation import gettext as _
    from django.views.defaults import page_not_found

    return _api_error(request, 404, 'not_found', _('Topilmadi.'), lambda r: page_not_found(r, exception))


def json_500(request):
    from django.utils.translation import gettext as _
    from django.views.defaults import server_error

    return _api_error(request, 500, 'server_error', _("Ichki xatolik. Birozdan so'ng qayta urinib ko'ring."), server_error)
