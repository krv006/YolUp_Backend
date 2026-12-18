"""Katalogdan (havolasiz) yozilish so'rovi o'qituvchiga ko'rinadi va bildirishnoma boradi (APK sinovi, T-14)."""
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment
from apps.notifications.models import NotificationRecipient


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


class EnrollRequestNoticeTests(APITestCase):
    def setUp(self):
        self.teacher = make('er_t', User.Role.TEACHER)
        self.student = make('er_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Matematika')

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def enroll(self):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client_for(self.student).post(f'/api/v1/courses/{self.course.id}/enroll/', {}, format='json')

    def notices(self):
        return list(NotificationRecipient.objects.filter(user=self.teacher).values_list(
            'notification__kind', 'notification__description', 'notification__link_type', 'notification__link_id',
        ))

    def test_teacher_gets_a_notification_and_sees_the_request(self):
        self.assertIn(self.enroll().status_code, (200, 201))
        self.assertEqual(self.notices(), [(
            'enrollment.requested', "er_s «Matematika» guruhiga qo'shilish so'rovini yubordi.", 'course', str(self.course.id),
        )])
        listed = self.client_for(self.teacher).get('/api/v1/courses/requests/').json()
        self.assertEqual(listed['count'], 1)

    def test_repeated_press_does_not_send_a_second_notice(self):
        self.enroll()
        self.enroll()
        self.assertEqual(len(self.notices()), 1)
        self.assertEqual(Enrollment.objects.filter(course=self.course, student=self.student).count(), 1)

    def test_a_declined_student_asking_again_notifies_again(self):
        self.enroll()
        Enrollment.objects.filter(course=self.course).update(status=Enrollment.Status.DECLINED)
        self.enroll()
        self.assertEqual(len(self.notices()), 2)

    def test_teacher_adding_a_student_does_not_notify_the_teacher(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.client_for(self.teacher).post(
                f'/api/v1/courses/{self.course.id}/enroll/', {'student_id': str(self.student.id)}, format='json',
            )
        self.assertEqual([n for n in self.notices() if n[0] == 'enrollment.requested'], [])


class NewLessonEventTests(APITestCase):
    """Yangi dars qo'shilganda o'quvchilarga jonli hodisa boradi; tugagan dars vaqtni band qilmaydi (APK sinovi, D15/D16)."""

    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        self.teacher = make('nl_t', User.Role.TEACHER)
        self.student = make('nl_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Fizika')
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        self.when = timezone.now() + timedelta(days=3)
        self.client = APIClient()
        self.client.force_authenticate(self.teacher)

    def student_notices(self):
        return list(NotificationRecipient.objects.filter(user=self.student, notification__kind='lesson.scheduled'))

    def test_new_lesson_notifies_the_students_once(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post('/api/v1/lessons/', {'course': str(self.course.id), 'starts_at': self.when.isoformat(), 'duration_min': 60}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(self.student_notices()), 1)

    def test_bulk_create_sends_a_single_event(self):
        from datetime import timedelta

        items = [{'title': f'D{i}', 'starts_at': (self.when + timedelta(days=i)).isoformat(), 'duration_min': 45} for i in range(3)]
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post('/api/v1/lessons/bulk/', {'course': str(self.course.id), 'lessons': items}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(self.student_notices()), 1)

    def test_finished_lesson_does_not_block_the_slot(self):
        from apps.lessons.models import Lesson

        Lesson.objects.create(course=self.course, starts_at=self.when, duration_min=60, status=Lesson.Status.FINISHED)
        r = self.client.get('/api/v1/lessons/conflicts/', {'start': self.when.isoformat(), 'duration': 60})
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        found = body if isinstance(body, list) else body.get('conflicts', body.get('results', []))
        self.assertEqual(len(found), 0, body)

    def test_bulk_across_two_courses_notifies_each_courses_students(self):
        from datetime import timedelta

        other = Course.objects.create(teacher=self.teacher, title='Kimyo')
        other_student = make('nl_s2', User.Role.STUDENT)
        Enrollment.objects.create(course=other, student=other_student, status=Enrollment.Status.APPROVED)
        items = [
            {'course': str(self.course.id), 'title': 'A', 'starts_at': (self.when).isoformat(), 'duration_min': 45},
            {'course': str(other.id), 'title': 'B', 'starts_at': (self.when + timedelta(days=1)).isoformat(), 'duration_min': 45},
        ]
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post('/api/v1/lessons/bulk/', {'lessons': items}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(self.student_notices()), 1)
        self.assertEqual(NotificationRecipient.objects.filter(user=other_student, notification__kind='lesson.scheduled').count(), 1)
