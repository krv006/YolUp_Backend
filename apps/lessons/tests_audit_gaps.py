"""E2E auditida topilgan bildirishnoma bo'shliqlari: kim nima qilganda kimga xabar borishi kerak (2026-12-18)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.homework.models import Assignment
from apps.lessons.models import Course, Enrollment, Lesson
from apps.notifications.models import NotificationRecipient
from apps.quizzes.models import Quiz


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


def api(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def kinds(user):
    return list(NotificationRecipient.objects.filter(user=user).values_list('notification__kind', flat=True))


class Base(APITestCase):
    def setUp(self):
        self.teacher = make('ag_t', User.Role.TEACHER)
        self.student = make('ag_s', User.Role.STUDENT)
        self.other = make('ag_s2', User.Role.STUDENT)
        self.parent = make('ag_p', User.Role.PARENT)
        self.stranger = make('ag_p2', User.Role.PARENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        for s in (self.student, self.other):
            Enrollment.objects.create(course=self.course, student=s, status='approved', joined_at=timezone.now() - timedelta(days=30))
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status='approved')


class NewItemKindTests(Base):
    """Yangi vazifa/test xabari `kind` siz ketardi: `muted_kinds` ishlamasdi, ro'yxatda sarlavha noto'g'ri edi."""

    def test_new_assignment_has_a_kind_and_title(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = api(self.teacher).post('/api/v1/homework/assignments/', {'course_id': str(self.course.id), 'title': 'Misollar'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        row = NotificationRecipient.objects.filter(user=self.student).get().notification
        self.assertEqual(row.kind, 'new_assignment')
        from apps.notifications.serializers import category_of, title_of
        self.assertEqual((title_of(row.kind, row.link_type), category_of(row.kind, row.link_type)), ('Yangi vazifa', 'assignment'))

    def test_new_quiz_has_a_kind_and_title(self):
        qs = [{'text': 'Q', 'type': 'single', 'points': 1, 'options': [{'text': 'a', 'is_correct': True, 'order': 0}, {'text': 'b', 'is_correct': False, 'order': 1}]}]
        with self.captureOnCommitCallbacks(execute=True):
            r = api(self.teacher).post('/api/v1/quizzes/', {'course': str(self.course.id), 'topic': 'T', 'title': 'Test 1', 'questions': qs, 'status': 'published'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        row = NotificationRecipient.objects.filter(user=self.student).get().notification
        self.assertEqual(row.kind, 'new_quiz')
        from apps.notifications.serializers import title_of
        self.assertEqual(title_of(row.kind, row.link_type), 'Yangi test')

    def test_a_student_who_muted_new_assignments_gets_none(self):
        self.student.muted_kinds = ['new_assignment']
        self.student.save(update_fields=['muted_kinds'])
        with self.captureOnCommitCallbacks(execute=True):
            api(self.teacher).post('/api/v1/homework/assignments/', {'course_id': str(self.course.id), 'title': 'M'}, format='json')
        self.assertEqual(kinds(self.student), [])


class ParentNoticeTests(Base):
    def test_link_approval_tells_the_parent(self):
        link = ParentChildLink.objects.create(parent=self.stranger, student=self.student, status='pending')
        with self.captureOnCommitCallbacks(execute=True):
            r = api(self.student).post(f'/api/v1/auth/links/{link.id}/respond/', {'action': 'approve'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(kinds(self.stranger), ['link.approved'])

    def test_cancelled_lesson_reaches_the_parent_once(self):
        ParentChildLink.objects.create(parent=self.parent, student=self.other, status='approved')  # bir ota-ona, ikki bola
        lesson = Lesson.objects.create(course=self.course, starts_at=timezone.now() + timedelta(days=1), duration_min=60)
        with self.captureOnCommitCallbacks(execute=True):
            r = api(self.teacher).post(f'/api/v1/lessons/{lesson.id}/cancel/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(kinds(self.parent), ['lesson_cancelled'])
        self.assertEqual(kinds(self.stranger), [])  # bog'lanmagan ota-onaga bormaydi

    def test_reviewed_homework_reaches_the_parent_only_when_shared(self):
        from apps.homework.models import Submission

        a = Assignment.objects.create(course=self.course, title='V', status=Assignment.Status.ACTIVE)
        sub = Submission.objects.create(assignment=a, student=self.student, comment='x', status='pending_review')
        r = api(self.teacher).post(f'/api/v1/homework/submissions/{sub.id}/review/', {'grade_value': 5, 'share_with_parent': False}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(kinds(self.parent), [])
        sub2 = Submission.objects.create(assignment=Assignment.objects.create(course=self.course, title='V2', status='active'), student=self.student, comment='y', status='pending_review')
        r = api(self.teacher).post(f'/api/v1/homework/submissions/{sub2.id}/review/', {'grade_value': 4, 'share_with_parent': True}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(kinds(self.parent), ['homework_reviewed'])


class RemovedFromGroupTests(Base):
    def test_teacher_removing_a_student_notifies_the_student(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = api(self.teacher).post(f'/api/v1/courses/{self.course.id}/unenroll/', {'student_id': str(self.student.id)}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(kinds(self.student), ['enrollment.removed'])

    def test_leaving_on_your_own_sends_nothing_to_yourself(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = api(self.student).post(f'/api/v1/courses/{self.course.id}/unenroll/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(kinds(self.student), [])


class ChildAcceptedTests(Base):
    def test_parent_is_told_when_the_child_is_accepted_into_a_group(self):
        newcomer = make('ag_new', User.Role.STUDENT)
        ParentChildLink.objects.create(parent=self.parent, student=newcomer, status='approved')
        enrollment = Enrollment.objects.create(course=self.course, student=newcomer, status='pending')
        with self.captureOnCommitCallbacks(execute=True):
            r = api(self.teacher).post('/api/v1/courses/requests/respond/', {'enrollment_id': str(enrollment.id), 'action': 'approve'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(kinds(newcomer), ['enrollment.approved'])
        self.assertEqual(kinds(self.parent), ['enrollment.approved'])
        self.assertEqual(kinds(self.stranger), [])
