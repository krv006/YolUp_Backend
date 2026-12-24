"""Himoyalangan fayllar `Range` so'rovini bajaradi: mobil pleer ovozni bo'lak-bo'lak o'qiydi (butun faylni olsa to'xtab qolardi)."""
from apps.accounts.models import User
from apps.homework import tests_voice
from apps.homework.tests_voice import AUDIO, audio


class RangedFileTests(tests_voice.HomeworkBase):
    URL = tests_voice.AssignmentVoiceTests.URL
    create = tests_voice.AssignmentVoiceTests.create

    def fetch(self, url, range_header=None, user=None):
        extra = {'HTTP_RANGE': range_header} if range_header else {}
        response = self.api(user or self.teacher).get(url, **extra)
        body = b''.join(response.streaming_content) if response.streaming else response.content
        response.close()
        return response, body

    def setUp(self):
        super().setUp()
        self.url = self.create(voice=audio()).json()['voice']['url']
        self.size = len(AUDIO)

    def test_open_ended_range_returns_the_tail(self):
        response, body = self.fetch(self.url, 'bytes=10-')
        self.assertEqual((response.status_code, body), (206, AUDIO[10:]))
        self.assertEqual(response['Content-Range'], f'bytes 10-{self.size - 1}/{self.size}')
        self.assertEqual(response['Content-Length'], str(self.size - 10))
        self.assertEqual(response['Content-Type'], 'audio/webm')
        self.assertEqual(response['Accept-Ranges'], 'bytes')

    def test_bounded_range(self):
        response, body = self.fetch(self.url, 'bytes=4-7')
        self.assertEqual((response.status_code, body), (206, AUDIO[4:8]))

    def test_without_or_with_odd_range_the_whole_file_is_returned(self):
        for header in (None, 'bytes=-5', 'bytes=9-2', 'items=0-1', 'bytes=' + '9' * 5000 + '-'):
            response, body = self.fetch(self.url, header)
            self.assertEqual((response.status_code, body), (200, AUDIO), header)

    def test_start_past_the_end_is_416(self):
        response, _body = self.fetch(self.url, f'bytes={self.size}-')
        self.assertEqual((response.status_code, response['Content-Range']), (416, f'bytes */{self.size}'))

    def test_download_keeps_the_file_name_on_a_partial_answer(self):
        row = self.api(self.teacher).post(
            '/api/v1/materials/', {'course': str(self.course.id), 'file': audio('dars.pdf', b'%PDF-1.4 0123456789')},
            format='multipart')
        self.assertEqual(row.status_code, 201, row.content)
        response, body = self.fetch(row.json()['url'], 'bytes=0-3')
        self.assertEqual((response.status_code, body), (206, b'%PDF'))
        self.assertIn('attachment', response['Content-Disposition'])

    def test_stranger_gets_no_bytes(self):
        stranger = User.objects.create_user(username='rf_stranger', password='x', role='student')
        response, _body = self.fetch(self.url, 'bytes=0-3', user=stranger)
        self.assertIn(response.status_code, (403, 404))

