"""O'qituvchi darsga kirsa dars boshlanadi (rejalashtirilgan soatdan oldin ham) va guruh o'quvchilariga
"<O'qituvchi> darsga kirdi. Darsga qo'shiling!" bildirishnomasi boradi (2026-12-05)."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment, Lesson
from apps.notifications.models import NotificationRecipient


def make(username, role, first_name='', last_name=''):
    user = User(username=username, role=role, first_name=first_name, last_name=last_name)
    user.set_password('StrongPass123!')
    user.save()
    return user


class LessonStartedNoticeTests(APITestCase):
    def setUp(self):
        self.teacher = make('ls_t', User.Role.TEACHER, 'Malika', 'Karimova')
        self.s1 = make('ls_s1', User.Role.STUDENT)
        self.s2 = make('ls_s2', User.Role.STUDENT)
        self.waiting = make('ls_s3', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Ingliz tili')
        for student in (self.s1, self.s2):
            Enrollment.objects.create(course=self.course, student=student, status=Enrollment.Status.APPROVED)
        Enrollment.objects.create(course=self.course, student=self.waiting, status=Enrollment.Status.PENDING)
        # 16:00 dagi dars, o'qituvchi 1 soat oldin kiradi
        self.lesson = Lesson.objects.create(course=self.course, title='Present Perfect',
                                            starts_at=timezone.now() + timedelta(minutes=20), duration_min=120)

    def token(self, user):
        client = APIClient()
        client.force_authenticate(user)
        with self.captureOnCommitCallbacks(execute=True):
            return client.post('/api/v1/live/token/', {'lesson_id': str(self.lesson.id)})

    def notices(self, user):
        return list(NotificationRecipient.objects.filter(user=user, notification__kind='lesson.started')
                    .values_list('notification__description', 'notification__link_type', 'notification__link_id'))

    def test_students_cannot_enter_before_the_teacher(self):
        self.assertEqual(self.token(self.s1).status_code, 400)
        self.assertEqual(self.notices(self.s1), [])

    def test_teacher_entering_early_starts_the_lesson_and_notifies_the_group(self):
        self.assertEqual(self.token(self.teacher).status_code, 200)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.LIVE)
        for student in (self.s1, self.s2):
            [(text, link_type, link_id)] = self.notices(student)
            self.assertIn('Malika Karimova darsga kirdi', text)
            self.assertIn("qo'shiling", text)
            self.assertEqual((link_type, link_id), ('lesson', str(self.lesson.id)))
        self.assertEqual(self.notices(self.waiting), [])  # tasdiqlanmagan o'quvchi darsga kira olmaydi
        self.assertEqual(self.notices(self.teacher), [])
        self.assertEqual(self.token(self.s1).status_code, 200)  # endi o'quvchi kira oladi

    def test_teacher_rejoining_does_not_notify_again(self):
        self.token(self.teacher)
        self.token(self.teacher)
        self.assertEqual(len(self.notices(self.s1)), 1)

    def test_muted_kind_is_respected(self):
        self.s2.muted_kinds = ['lesson.started']
        self.s2.save(update_fields=['muted_kinds'])
        self.token(self.teacher)
        self.assertEqual(self.notices(self.s2), [])
        self.assertEqual(len(self.notices(self.s1)), 1)
