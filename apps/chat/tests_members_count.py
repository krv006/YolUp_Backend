"""Kurs guruhi xonasida `members_count` (o'qituvchi + tasdiqlangan o'quvchilar) va `online_count <= members_count` (APK sinovi, D2)."""
from apps.chat.tests_contacts import BaseChatRules


class CourseRoomCountsTests(BaseChatRules):
    def test_course_room_reports_members_and_online_never_exceeds_it(self):
        rooms = self.api(self.student).get('/api/v1/chat/rooms/').json()['results']
        room = next(r for r in rooms if r['title'] == 'A')
        self.assertEqual(room['members_count'], 3)  # o'qituvchi + 2 tasdiqlangan o'quvchi (BaseChatRules)
        self.assertLessEqual(room['online_count'], room['members_count'])

    def test_direct_rooms_have_no_members_count(self):
        from apps.chat.models import ChatRoom

        self.assertTrue(ChatRoom.objects.filter(kind=ChatRoom.Kind.COURSE).exists())
        payloads = self.api(self.teacher).get('/api/v1/chat/rooms/').json()['results']
        for room in payloads:
            if room['kind'] == 'direct':
                self.assertIsNone(room['members_count'])
