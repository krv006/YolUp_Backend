"""Kanalni hech kimni tanlamasdan ochish: a'zolar keyin qo'shiladi."""
from apps.chat.models import ChatRoom, RoomMember
from apps.chat.tests_contacts import BaseChatRules

URL = '/api/v1/chat/channels/'


class EmptyChannelTests(BaseChatRules):
    def test_a_channel_opens_without_groups_or_students(self):
        for extra in ({}, {'course_ids': [], 'student_ids': []}, {'course_ids': None, 'student_ids': None},
                      {'course_ids': '', 'student_ids': ''}):
            with self.subTest(extra=extra):
                r = self.api(self.teacher).post(URL, {'title': 'Kanal', **extra}, format='json')
                self.assertEqual(r.status_code, 201, r.content)
                self.assertEqual((r.json()['members_count'], r.json()['can_write'], r.json()['courses']), (1, True, []))
                self.assertFalse(RoomMember.objects.filter(room_id=r.json()['id']).exists())
                ChatRoom.objects.filter(pk=r.json()['id']).delete()  # bitta o'qituvchida bitta kanal

    def test_a_form_without_lists_also_works(self):
        for extra in ({}, {'course_ids': '', 'student_ids': ''}):
            with self.subTest(extra=extra):
                r = self.api(self.teacher).post(URL, {'title': 'Kanal', **extra}, format='multipart')
                self.assertEqual(r.status_code, 201, r.content)
                ChatRoom.objects.filter(pk=r.json()['id']).delete()

    def test_the_empty_channel_is_fully_usable_and_members_join_later(self):
        room_id = self.api(self.teacher).post(URL, {'title': 'Kanal'}, format='json').json()['id']
        self.assertIn(room_id, [r['id'] for r in self.api(self.teacher).get('/api/v1/chat/rooms/').json()['results']])
        messages = f'/api/v1/chat/rooms/{room_id}/messages/'
        self.assertEqual(self.api(self.teacher).post(messages, {'text': 'Birinchi post'}, format='json').status_code, 201)
        self.assertEqual(self.api(self.teacher).get(f'{URL}{room_id}/members/').status_code, 200)
        self.assertEqual(self.api(self.student).get(messages).status_code, 404)
        added = self.api(self.teacher).post(f'{URL}{room_id}/members/', {'course_ids': [str(self.course.id)]}, format='json')
        self.assertEqual(added.json(), {'added': 3})  # ikki o'quvchi va bitta ota-ona
        self.assertEqual([m['text'] for m in self.api(self.student).get(messages).json()], ['Birinchi post'])
