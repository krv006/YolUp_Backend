"""Global qidiruv: guruhlar, darslar, testlar, xabarlar va odamlar — hammasi rol bo'yicha cheklangan (faqat ko'rish huquqi bor narsalar)."""
from urllib.parse import urlencode

from django.db.models import Q
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import selectors as account_selectors
from apps.accounts.models import User
from apps.chat import contacts as chat_contacts
from apps.chat import selectors as chat_selectors
from apps.chat.models import Message
from apps.lessons import selectors as lesson_selectors
from apps.quizzes import selectors as quiz_selectors

TYPES = ('groups', 'lessons', 'quizzes', 'messages', 'people')
PER_TYPE_IN_ALL = 5
MIN_QUERY = 2


# Har tur: (so'rov, qator yasovchi). Sanash va sahifa bazada (`count()`, `[a:b]`) — hamma mos qator xotiraga yuklanmaydi (2026-12-06).
def _groups(user, q):
    return lesson_selectors.courses_for(user).filter(Q(title__icontains=q) | Q(subject__icontains=q)).distinct().order_by('title')


def _group_row(user, q, c):
    return {'type': 'groups', 'id': str(c.id), 'title': c.title, 'subtitle': c.get_subject_display()}


def _lessons(user, q):
    return (lesson_selectors.lessons_for(user).filter(Q(title__icontains=q) | Q(course__title__icontains=q))
            .select_related('course').order_by('-starts_at'))


def _lesson_row(user, q, lesson):
    return {
        'type': 'lessons', 'id': str(lesson.id), 'title': lesson.title or lesson.course.title,
        'subtitle': lesson.course.title, 'starts_at': lesson.starts_at, 'status': lesson.status,
    }


def _quizzes(user, q):
    return (quiz_selectors.quizzes_for(user).filter(Q(title__icontains=q) | Q(topic__icontains=q))
            .select_related('course').order_by('-created_at'))


def _quiz_row(user, q, quiz):
    return {'type': 'quizzes', 'id': str(quiz.id), 'title': quiz.title or quiz.topic, 'subtitle': quiz.course.title if quiz.course_id else ''}


def _messages(user, q):
    return (
        Message.objects.filter(
            room_id__in=chat_selectors.rooms_for(user).values('id'), deleted_at__isnull=True, kind=Message.Kind.USER, text__icontains=q,
        )
        .exclude(hides__user=user)
        .select_related('room', 'room__course', 'room__teacher', 'room__student', 'sender').order_by('-created_at')
    )


def _message_row(user, q, message):
    text = ' '.join(message.text.split())
    at = text.lower().find(q.lower())
    start = max(0, at - 30)
    return {
        'type': 'messages', 'id': str(message.id), 'room_id': str(message.room_id), 'message_id': str(message.id),
        'title': text[start:start + 120], 'subtitle': (message.room.course.title if message.room.course_id else '') or message.room.title_for(user),
        'sender': message.sender.get_full_name() or message.sender.username, 'created_at': message.created_at,
    }


def _people(user, q):
    if user.role not in (User.Role.TEACHER, User.Role.STUDENT, User.Role.PARENT):
        return []  # username — butun platformadan, ism — faqat suhbati borlar orasidan (`@` ixtiyoriy)
    return chat_contacts.people_search(user, q)


def _person_row(user, q, p):
    return {
        'type': 'people', 'id': p['id'], 'title': p['name'], 'subtitle': f"@{p['username']}", 'role': p['role'],
        'avatar': p['avatar'], 'room_id': p['room_id'], 'direct_status': p['direct_status'], 'can_message': p['can_message'],
    }


FINDERS = {
    'groups': (_groups, _group_row), 'lessons': (_lessons, _lesson_row), 'quizzes': (_quizzes, _quiz_row),
    'messages': (_messages, _message_row), 'people': (_people, _person_row),
}


def _count(rows) -> int:
    return len(rows) if isinstance(rows, list) else rows.count()


def _page(user, q, kind, start, stop) -> tuple[list, int]:
    find, row = FINDERS[kind]
    rows = find(user, q)
    return [row(user, q, item) for item in rows[start:stop]], _count(rows)


class SearchView(APIView):
    """`GET /search/?q=&type=all|groups|lessons|quizzes|messages|people&page=&page_size=`.

    `type=all` (standart) — har turdan 5 tadan (`counts` — har turdagi jami). Bitta tur — sahifalangan ro'yxat. Ikki harfdan
    qisqa so'rov — bo'sh natija."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        q = (request.query_params.get('q') or '').strip()
        kind = request.query_params.get('type') or 'all'
        if kind != 'all' and kind not in TYPES:
            raise ValidationError({'type': f"Mumkin: all, {', '.join(TYPES)}"})
        if len(q) < MIN_QUERY:
            return Response({'count': 0, 'next': None, 'previous': None, 'results': [], 'counts': {}})
        if kind == 'all':
            results, counts = [], {}
            for name in TYPES:
                rows, counts[name] = _page(request.user, q, name, 0, PER_TYPE_IN_ALL)
                results.extend(rows)
            return Response({'count': len(results), 'next': None, 'previous': None, 'results': results, 'counts': counts})
        try:
            size = max(1, min(int(request.query_params.get('page_size', 20)), 50))
            page = max(1, int(request.query_params.get('page', 1)))
        except ValueError:
            raise ValidationError({'page': "Son bo'lishi kerak."}) from None
        start = (page - 1) * size
        rows, total = _page(request.user, q, kind, start, start + size)
        base = request.build_absolute_uri(request.path)
        extra = '&' + urlencode({'q': q, 'type': kind, 'page_size': size})
        return Response({
            'count': total,
            'next': f'{base}?page={page + 1}{extra}' if start + size < total else None,
            'previous': f'{base}?page={page - 1}{extra}' if page > 1 else None,
            'results': rows, 'counts': {kind: total},
        })
