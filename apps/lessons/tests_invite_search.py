"""Guruhga qo'shish uchun o'quvchi qidirish (`search-students`, 2026-12-05): username — butun platformadan,
ism — faqat o'qituvchiga 1:1 yozgan o'quvchilar orasidan; boshidagi `@` ixtiyoriy."""
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.chat.models import ChatRoom
from apps.lessons.models import Course, Enrollment

PASSWORD = 'StrongPass123!'


def make(username, role, **extra):
    user = User(username=username, role=role, **extra)
    user.set_password(PASSWORD)
    user.save()
    return user


class InviteSearchTests(APITestCase):
    def setUp(self):
        self.teacher = make('t1', User.Role.TEACHER)
        self.other_teacher = make('t2', User.Role.TEACHER)
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra')
        self.writer = make('krv006', User.Role.STUDENT, first_name='Kamron', last_name='Valiyev')
        self.stranger = make('zz_stranger', User.Role.STUDENT, first_name='Kamron')

    def search(self, q):
        self.client.force_authenticate(self.teacher)
        resp = self.client.get(f'/api/v1/courses/{self.course.id}/search-students/', {'q': q})
        self.assertEqual(resp.status_code, 200, resp.content)
        return [row['username'] for row in resp.json()]

    def direct(self, student, status=ChatRoom.DirectStatus.PENDING, teacher=None):
        return ChatRoom.objects.create(kind=ChatRoom.Kind.DIRECT, teacher=teacher or self.teacher, student=student,
                                       direct_status=status)

    def test_username_is_platform_wide_with_or_without_at(self):
        for q in ('krv006', '@krv006', '@ krv006', 'KRV006', 'krv0'):
            self.assertEqual(self.search(q), ['krv006'], q)
        self.assertEqual(self.search('stranger'), ['zz_stranger'])

    def test_name_only_finds_students_who_wrote_to_this_teacher(self):
        self.assertEqual(self.search('Kamron'), [])  # hech kim yozmagan
        self.direct(self.stranger, teacher=self.other_teacher)  # boshqa o'qituvchiga yozgan — sanalmaydi
        self.assertEqual(self.search('Kamron'), [])
        self.direct(self.writer)
        self.assertEqual(self.search('Kamron'), ['krv006'])
        self.assertEqual(self.search('@kamron valiyev'), ['krv006'])
        self.assertNotIn('zz_stranger', self.search('Kamron'))

    def test_blocked_chat_does_not_count(self):
        self.direct(self.writer, ChatRoom.DirectStatus.BLOCKED)
        self.assertEqual(self.search('Kamron'), [])
        self.assertEqual(self.search('krv006'), ['krv006'])  # username bilan baribir topiladi

    def test_exact_username_first_and_enroll_status(self):
        make('krv0061', User.Role.STUDENT)
        make('a_krv006', User.Role.STUDENT)
        Enrollment.objects.create(course=self.course, student=self.writer, status=Enrollment.Status.APPROVED)
        self.client.force_authenticate(self.teacher)
        rows = self.client.get(f'/api/v1/courses/{self.course.id}/search-students/', {'q': '@krv006'}).json()
        self.assertEqual([r['username'] for r in rows], ['krv006', 'krv0061', 'a_krv006'])
        self.assertEqual(rows[0]['enroll_status'], 'approved')

    def test_invite_code_still_works(self):
        code = User.objects.get(pk=self.writer.pk).invite_code
        self.assertTrue(code)
        self.assertEqual(self.search(code), ['krv006'])

    def test_only_the_course_teacher(self):
        self.client.force_authenticate(self.other_teacher)
        resp = self.client.get(f'/api/v1/courses/{self.course.id}/search-students/', {'q': 'krv006'})
        self.assertIn(resp.status_code, (403, 404))
