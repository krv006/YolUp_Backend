"""Ota-ona chatlarida farzandining o'qituvchilari darhol ko'rinib turishi uchun: tasdiqlangan bog'lanish + tasdiqlangan
guruh a'zoligi bo'lsa 1:1 xona ochiq (ACTIVE) holda yaratiladi. Mavjud xona (bloklangan, spam, kutilayotgan) o'zgarmaydi."""
from apps.accounts.models import ParentChildLink
from apps.lessons.models import Enrollment

from .models import ChatRoom


def open_for_student(student_id) -> None:
    parent_ids = list(ParentChildLink.objects.filter(
        student_id=student_id, status=ParentChildLink.Status.APPROVED,
    ).values_list('parent_id', flat=True))
    if not parent_ids:
        return
    teacher_ids = set(Enrollment.objects.filter(
        student_id=student_id, status=Enrollment.Status.APPROVED, course__teacher__is_active=True,
    ).values_list('course__teacher_id', flat=True))
    for parent_id in parent_ids:
        for teacher_id in teacher_ids:
            ChatRoom.objects.get_or_create(
                kind=ChatRoom.Kind.DIRECT, teacher_id=teacher_id, student_id=parent_id,
                defaults={'direct_status': ChatRoom.DirectStatus.ACTIVE},
            )
