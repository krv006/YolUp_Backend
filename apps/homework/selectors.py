"""Vazifa kimga ko'rinadi — YAGONA qoida (2026-12-20). Vazifa guruhning faqat ba'zi o'quvchilariga berilgan bo'lishi mumkin
(`Assignment.assigned_students`, bo'sh = hamma). Ro'yxat, dars kartasi, hisobot va sonlar shu yerdan o'tadi: aks holda o'quvchi
"1 ta vazifa" ni ko'radi-yu, ichiga kirganda u chiqmaydi."""
from collections import defaultdict

from django.db.models import Exists, OuterRef

from apps.accounts.models import ParentChildLink, User

from .models import Assignment

_through = Assignment.assigned_students.through


def for_students(queryset, student_ids):
    """Shu o'quvchilardan kamida bittasiga berilgan vazifalar."""
    rows = _through.objects.filter(assignment=OuterRef('pk'))
    return queryset.filter(~Exists(rows) | Exists(rows.filter(user__in=student_ids)))


def for_viewer(queryset, user):
    """O'quvchi — o'ziga, ota-ona — farzandiga berilganlari; o'qituvchi va admin uchun cheklov yo'q."""
    if user.role == User.Role.STUDENT:
        return for_students(queryset, [user.pk])
    if user.role == User.Role.PARENT:
        return for_students(queryset, ParentChildLink.objects.filter(
            parent=user, status=ParentChildLink.Status.APPROVED).values('student_id'))
    return queryset


def audience_map(assignments) -> dict:
    """{vazifa_id: {o'quvchi_id}} — faqat cheklangan vazifalar; kalit yo'q bo'lsa guruhdagi hammaga berilgan."""
    audience = defaultdict(set)
    for assignment_id, user_id in _through.objects.filter(assignment__in=assignments).values_list('assignment_id', 'user_id'):
        audience[assignment_id].add(user_id)
    return dict(audience)
