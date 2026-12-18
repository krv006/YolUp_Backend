"""Fon ishi: joyida (sinxron) bajarilganda so'rov/test tranzaksiyasining DB ulanishi YOPILMAYDI; alohida oqimda esa tozalanadi."""
import threading
from unittest import mock

from django.test import SimpleTestCase, override_settings

from apps.core import background


class BackgroundConnectionTests(SimpleTestCase):
    @override_settings(BACKGROUND_ASYNC=False)
    def test_inline_run_does_not_close_the_callers_connection(self):
        ran = []
        with mock.patch.object(background, 'close_old_connections') as closer:
            background.run(lambda: ran.append(1))
        self.assertEqual(ran, [1])
        closer.assert_not_called()

    @override_settings(BACKGROUND_ASYNC=True)
    def test_pool_thread_cleans_up_its_own_connection(self):
        done = threading.Event()
        with mock.patch.object(background, 'close_old_connections', side_effect=lambda: done.set()) as closer:
            background.run(lambda: None)
            self.assertTrue(done.wait(5))
        closer.assert_called()

    @override_settings(BACKGROUND_ASYNC=False)
    def test_a_failing_job_does_not_raise_to_the_caller(self):
        def boom():
            raise RuntimeError('boom')

        with mock.patch.object(background, 'close_old_connections'):
            background.run(boom)  # istisno ko'tarilmaydi, faqat logga yoziladi
