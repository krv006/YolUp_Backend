"""Chat push'idagi media yozuvi ("Rasm", "Ovozli xabar"...) oluvchining tilida."""
from unittest import mock

from django.core.cache import cache

from apps.accounts.models import User
from apps.chat import push
from apps.chat.models import Message
from apps.chat.tests_v2 import ChatV2Base
from apps.notifications.services import text_for


class ChatPushLanguageTests(ChatV2Base):
    def setUp(self):
        super().setUp()
        cache.clear()
        User.objects.filter(username='s1').update(preferred_language='ru')
        User.objects.filter(username='s3').update(preferred_language='en')

    def bodies(self, **fields):
        cache.clear()
        message = Message.objects.create(room=self.room, sender=self.teacher, **fields)
        with mock.patch('apps.notifications.services.send_web_push'), \
                mock.patch('apps.notifications.services.send_mobile_push') as mobile:
            push._send(message.id)
        note = mobile.call_args.args[0]
        return {lang: text_for(note, lang).split(': ', 1)[1] for lang in ('uz', 'ru', 'en')}

    def test_media_placeholder_is_in_each_recipients_language(self):
        expected = {
            Message.Type.VOICE: ('🎤 Ovozli xabar', '🎤 Голосовое сообщение', '🎤 Voice message'),
            Message.Type.IMAGE: ('📷 Rasm', '📷 Фото', '📷 Photo'),
            Message.Type.VIDEO: ('🎬 Video', '🎬 Видео', '🎬 Video'),
            Message.Type.FILE: ('📎 Fayl', '📎 Файл', '📎 File'),
        }
        for message_type, (uz, ru, en) in expected.items():
            with self.subTest(message_type):
                self.assertEqual(self.bodies(message_type=message_type, text=''), {'uz': uz, 'ru': ru, 'en': en})

    def test_typed_text_is_never_changed(self):
        self.assertEqual(set(self.bodies(text='Rasm <b> a<b').values()), {'Rasm <b> a<b'})
