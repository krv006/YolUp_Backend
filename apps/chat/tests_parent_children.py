"""O'qituvchi ota-ona bilan suhbatda uning qaysi o'quvchisining ota-onasi ekanini ko'radi (2026-12-22)."""
from rest_framework.test import APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.lessons.models import Course, Enrollment

from .models import ChatRoom


class ParentChildrenTests(APITestCase):
    def setUp(self):
        def make(name, role, first=''):
            return User.objects.create_user(username=name, password='x', role=role, first_name=first, is_approved=True)

        self.teacher, self.other = make('pc_t', 'teacher'), make('pc_t2', 'teacher')
        self.parent = make('pc_p', 'parent')
        self.mine, self.foreign, self.pending = make('pc_a', 'student', 'Ali'), make('pc_b', 'student', 'Vali'), make('pc_c', 'student', 'Gani')
        for child, status in ((self.mine, 'approved'), (self.foreign, 'approved'), (self.pending, 'pending')):
            ParentChildLink.objects.create(parent=self.parent, student=child, status=status)
        course, other = Course.objects.create(teacher=self.teacher, title='A'), Course.objects.create(teacher=self.other, title='B')
        for child, group in ((self.mine, course), (self.pending, course), (self.foreign, other)):
            Enrollment.objects.create(course=group, student=child, status='approved')
        self.room = ChatRoom.objects.filter(kind='direct', teacher=self.teacher, student=self.parent).get()

    def other_user(self, viewer):
        self.client.force_authenticate(viewer)
        response = self.client.get('/api/v1/chat/rooms/')
        self.assertEqual(response.status_code, 200, response.content)
        rows = response.json()['results']
        listed = next(row for row in rows if row['id'] == str(self.room.id))['other_user']
        self.assertEqual(self.client.get(f'/api/v1/chat/rooms/{self.room.id}/').json()['other_user']['children'], listed['children'])
        return listed

    def test_teacher_sees_only_own_students_of_the_parent(self):
        self.assertEqual(self.other_user(self.teacher)['children'], [{'id': str(self.mine.id), 'name': 'Ali'}])

    def test_parent_side_has_no_children_list(self):
        self.assertEqual(self.other_user(self.parent)['children'], [])
