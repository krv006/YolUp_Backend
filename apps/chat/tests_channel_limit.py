"""Bitta o'qituvchida bitta kanal (2026-12-24)."""
from apps.chat.models import ChatRoom
from apps.chat.tests_contacts import BaseChatRules


class OneChannelTests(BaseChatRules):
    def create(self, user=None, title='Yangiliklar'):
        return self.api(user or self.teacher).post('/api/v1/chat/channels/', {'title': title}, format='json')

    def test_a_second_channel_is_refused(self):
        self.assertEqual(self.create().status_code, 201)
        second = self.create(title='Ikkinchi')
        self.assertEqual(second.status_code, 400, second.content)
        self.assertEqual(ChatRoom.objects.filter(kind=ChatRoom.Kind.CHANNEL, teacher=self.teacher).count(), 1)

    def test_after_deleting_a_new_one_can_be_created_but_still_only_one(self):
        room_id = self.create().data['id']
        deleted = self.api(self.teacher).delete(f'/api/v1/chat/channels/{room_id}/')
        self.assertIn(deleted.status_code, (200, 204), deleted.content)
        self.assertEqual(self.create(title='Yangi').status_code, 201)
        self.assertEqual(self.create(title='Yana').status_code, 400)

    def test_the_limit_is_per_teacher(self):
        self.assertEqual(self.create().status_code, 201)
        self.assertEqual(self.create(user=self.other_teacher).status_code, 201)
