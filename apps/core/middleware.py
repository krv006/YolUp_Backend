"""Request ID middleware — har bir so'rovga qisqa unikal ID.

Frontend/loglar/audit bir so'rovni bitta ID orqali bog'laydi (debugging uchun oltin).
"""
import uuid

from django.http import JsonResponse
from django.utils.translation import gettext as _


class RequestIDMiddleware:
    HEADER = 'X-Request-ID'

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = request.headers.get(self.HEADER) or uuid.uuid4().hex[:12]
        response = self.get_response(request)
        response[self.HEADER] = request.request_id
        return response


class NullCharMiddleware:
    """JSON tanadagi NUL belgisi (`\\u0000`) Postgresda text maydonga yozilmaydi va 500 beradi — hamma endpoint uchun bitta 400."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in ('POST', 'PUT', 'PATCH') and 'json' in (request.content_type or ''):
            body = request.body
            if b'\\u0000' in body or b'\x00' in body:
                return JsonResponse({'success': False, 'error': {
                    'code': 'invalid', 'message': _("Matnda yaroqsiz belgi (NUL) bor."), 'details': None,
                }}, status=400)
        return self.get_response(request)
