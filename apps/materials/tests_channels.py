"""Materiallar: oylar kurs boshidan oxirigacha va kanal bo'limi (2026-12-22)."""
from datetime import datetime, timezone as dt_tz

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.chat.models import ChatRoom, Message, RoomMember
from apps.lessons.models import Lesson

from .tests import MaterialTests as Base


def upload(name):
    return SimpleUploadedFile(name, b'%PDF-1.4 x', content_type='application/octet-stream')


class MonthOrderTests(Base):
    def lessons(self, *moments):
        for moment in moments:
            Lesson.objects.create(course=self.course, starts_at=datetime(*moment, 10, 0, tzinfo=dt_tz.utc), duration_min=45)

    def folder(self, query='', **headers):
        return self.api(self.teacher).get(f'/api/v1/materials/courses/{self.course.id}/lessons/{query}', **headers).json()

    def test_months_and_lessons_run_from_the_start_of_the_course_to_its_end(self):
        self.lessons((2027, 2, 3), (2026, 12, 20), (2027, 1, 5), (2026, 12, 10))
        body = self.folder()
        self.assertEqual([m['month'] for m in body['months']], ['2026-12', '2027-01', '2027-02'])
        self.assertEqual([row['starts_at'][:10] for row in body['lessons']], ['2026-12-10', '2026-12-20', '2027-01-05', '2027-02-03'])

    def test_month_label_carries_the_year(self):
        self.lessons((2026, 12, 10), (2027, 1, 5))
        self.assertEqual([(m['label'], m['year']) for m in self.folder()['months']], [('Dekabr 2026', 2026), ('Yanvar 2027', 2027)])
        self.assertEqual([m['label'] for m in self.folder(HTTP_ACCEPT_LANGUAGE='ru')['months']], ['Декабрь 2026', 'Январь 2027'])
        self.assertEqual([m['label'] for m in self.folder(HTTP_ACCEPT_LANGUAGE='en')['months']], ['December 2026', 'January 2027'])


class ChannelMaterialTests(Base):
    def setUp(self):
        super().setUp()
        self.channel = ChatRoom.objects.create(kind=ChatRoom.Kind.CHANNEL, teacher=self.teacher, title='Yangiliklar')
        RoomMember.objects.create(room=self.channel, user=self.student)
        RoomMember.objects.create(room=self.channel, user=self.parent)

    def send(self, *names, **extra):
        resp = self.api(self.teacher).post(
            f'/api/v1/chat/rooms/{self.channel.id}/messages/', {'files': [upload(n) for n in names], 'text': 'post', **extra},
            format='multipart')
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def files(self, user, query=''):
        return self.api(user).get(f'/api/v1/materials/channels/{self.channel.id}/{query}')

    def test_channel_folder_is_listed_for_the_owner_and_members_only(self):
        self.send('a.pdf', 'b.docx')
        for user in (self.teacher, self.student, self.parent):
            rows = self.api(user).get('/api/v1/materials/channels/').json()
            self.assertEqual([(r['id'], r['title'], r['kind'], r['file_count']) for r in rows],
                             [(str(self.channel.id), 'Yangiliklar', 'channel', 2)], user.username)
        for user in (self.outsider, self.other_teacher):
            self.assertEqual(self.api(user).get('/api/v1/materials/channels/').json(), [])

    def test_files_open_in_the_channel_folder_and_can_be_filtered(self):
        self.send('a.pdf', 'jadval.xlsx')
        body = self.files(self.student).json()
        self.assertEqual(body['channel'], {'id': str(self.channel.id), 'title': 'Yangiliklar', 'kind': 'channel'})
        self.assertEqual({f['name'] for f in body['results']}, {'a.pdf', 'jadval.xlsx'})
        self.assertEqual([f['name'] for f in self.files(self.student, '?kind=pdf').json()['results']], ['a.pdf'])
        self.assertEqual([f['name'] for f in self.files(self.student, '?search=JAD').json()['results']], ['jadval.xlsx'])
        row = next(f for f in body['results'] if f['name'] == 'a.pdf')
        self.assertEqual(self.api(self.student).get(row['url']).status_code, 200)

    def test_strangers_and_wrong_rooms_are_closed(self):
        self.assertEqual(self.files(self.outsider).status_code, 403)
        self.assertEqual(self.files(self.other_teacher).status_code, 403)
        group = ChatRoom.objects.create(kind=ChatRoom.Kind.COURSE, course=self.course)
        self.assertEqual(self.api(self.teacher).get(f'/api/v1/materials/channels/{group.id}/').status_code, 404)

    def test_deleted_posts_and_plain_text_are_not_counted(self):
        post = self.send('a.pdf')
        self.api(self.teacher).post(f'/api/v1/chat/rooms/{self.channel.id}/messages/', {'text': 'faqat matn'}, format='json')
        Message.objects.filter(pk=post['id']).update(deleted_at=datetime.now(dt_tz.utc))
        self.assertEqual(self.api(self.student).get('/api/v1/materials/channels/').json()[0]['file_count'], 0)
        self.assertEqual(self.files(self.student).json()['results'], [])

    def test_a_file_closed_for_download_says_so(self):
        self.send('a.pdf', allow_download='false')
        self.assertFalse(self.files(self.student).json()['results'][0]['can_download'])
        self.assertTrue(self.files(self.teacher).json()['results'][0]['can_download'])


del Base  # aks holda bazaviy testlar shu faylda ham qayta yuradi
