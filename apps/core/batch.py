"""Bir nechta GET so'rovni bitta HTTP so'rovda bajarish (2026-12-05): `POST /api/v1/batch/`.

Sahifa ochilganda frontend bir vaqtda 5-15 ta GET yuboradi (profil, ro'yxat, sanoqlar, ...). Har biri alohida HTTP
ulanish, token tekshiruvi va navbat demak. Batch'da ular bitta so'rovda, bir worker ichida ketma-ket bajariladi.

- Faqat GET va faqat `/api/v1/` yoki `/api/admin/v1/` (admin panel, 2026-12-05) ostidagi yo'llar, batch'ning o'zi emas.
  20 tagacha. Admin panel uchun xuddi shu endpoint `/api/admin/v1/batch` manzilida ham bor (panel shartnomasi uslubida).
- Har ichki so'rov oddiy so'rov kabi: o'sha `Authorization` bilan autentifikatsiya, ruxsat, throttle, xato konverti.
- Javob: `{"results": [{"id", "status", "body"}]}` — tartib so'rovdagidek. Bittasining xatosi qolganlariga ta'sir qilmaydi.
- JSON bo'lmagan javob (fayl, PDF) qaytarilmaydi: `status: 400`, `error.code: "not_json"` — bunday manzilni to'g'ridan-to'g'ri oling.
"""
import json
import logging
import time
from urllib.parse import urlsplit

from django.http import Http404, HttpRequest, QueryDict
from django.urls import Resolver404, resolve
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger('apps.access')

MAX_REQUESTS = 20
PREFIXES = ('/api/v1/', '/api/admin/v1/')
SELF = ('/api/v1/batch/', '/api/admin/v1/batch')


class BatchItemSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=64, required=False, allow_blank=True)
    path = serializers.CharField(max_length=2000)

    def validate_path(self, value):
        parts = urlsplit(value)
        if parts.scheme or parts.netloc or not parts.path.startswith(PREFIXES) or parts.path.startswith(SELF):
            raise serializers.ValidationError(
                _("Faqat /api/v1/ yoki /api/admin/v1/ ostidagi yo'l (to'liq URL emas, batch'ning o'zi emas)."),
            )
        return value


class BatchSerializer(serializers.Serializer):
    requests = BatchItemSerializer(many=True, allow_empty=False, max_length=MAX_REQUESTS)


def _error(status: int, code: str, message) -> dict:
    return {'success': False, 'error': {'code': code, 'message': str(message), 'details': {}}}


def _subrequest(parent, path: str) -> HttpRequest:
    parts = urlsplit(path)
    request = HttpRequest()
    request.method = 'GET'
    request.path = request.path_info = parts.path
    request.META = {
        key: value for key, value in parent.META.items()
        if key.startswith('HTTP_') or key in ('REMOTE_ADDR', 'SERVER_NAME', 'SERVER_PORT', 'wsgi.url_scheme')
    }
    request.META.update({'REQUEST_METHOD': 'GET', 'PATH_INFO': parts.path, 'QUERY_STRING': parts.query})
    request.META.pop('CONTENT_LENGTH', None)
    request.META.pop('HTTP_CONTENT_LENGTH', None)
    request.GET = QueryDict(parts.query)
    request.COOKIES = parent.COOKIES
    request.request_id = getattr(parent, 'request_id', '-')
    request.LANGUAGE_CODE = getattr(parent, 'LANGUAGE_CODE', None)
    request._dont_enforce_csrf_checks = True
    return request


def _run(parent, path: str) -> tuple[int, object]:
    try:
        match = resolve(urlsplit(path).path)
    except Resolver404:
        return 404, _error(404, 'not_found', _("Bunday manzil yo'q."))
    request = _subrequest(parent, path)
    try:
        response = match.func(request, *match.args, **match.kwargs)
    except Http404:
        return 404, _error(404, 'not_found', _('Topilmadi.'))
    if hasattr(response, 'render') and callable(response.render) and not getattr(response, 'is_rendered', True):
        response.render()
    if getattr(response, 'streaming', False) or 'json' not in (response.get('Content-Type') or ''):
        return 400, _error(400, 'not_json', _("Bu manzil JSON qaytarmaydi: uni to'g'ridan-to'g'ri oling."))
    try:
        return response.status_code, json.loads(response.content or b'null')
    except ValueError:
        return 400, _error(400, 'not_json', _("Bu manzil JSON qaytarmaydi: uni to'g'ridan-to'g'ri oling."))


class BatchView(APIView):
    """`POST /api/v1/batch/` — `{"requests": [{"id": "me", "path": "/api/v1/auth/me/"}, ...]}` (20 tagacha, faqat GET)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = BatchSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        results = []
        for index, item in enumerate(ser.validated_data['requests']):
            started = time.monotonic()
            try:
                status, body = _run(request._request, item['path'])
            except Exception:  # noqa: BLE001 — bitta ichki xato butun batch'ni 500 qilmasin
                logger.exception('batch: ichki so\'rov yiqildi (%s)', item['path'])
                status, body = 500, _error(500, 'server_error', _('Serverda xatolik.'))
            logger.info('BATCH GET %s %s %dms user=%s rid=%s', item['path'], status, (time.monotonic() - started) * 1000,
                        request.user.pk, getattr(request._request, 'request_id', '-'))
            results.append({'id': item.get('id') or str(index), 'status': status, 'body': body})
        return Response({'results': results})
