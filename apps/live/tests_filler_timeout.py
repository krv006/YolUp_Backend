"""Tanaffus to'ldirgichida `ffmpeg` vaqti tugasa birlashtirish yiqilmaydi.

2026-12-24, production loglari: `_make_filler` dagi oxirgi kadrni olish (`-sseof`) 300 s da uzilib, istisno butun
birlashtirishni yiqitgan ("recording merge failed"), holbuki qora kadr zaxirasi bor.
"""
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from apps.live import services

REAL_RUN = subprocess.run


def slow(marker: str):
    """`marker` qatnashgan buyruq vaqtida tugamaydi, qolganlari haqiqiy `ffmpeg` da ishlaydi."""
    def run(cmd, **kwargs):
        if marker in cmd:
            raise subprocess.TimeoutExpired(cmd, kwargs.get('timeout'))
        return REAL_RUN(cmd, **kwargs)
    return run


class FillerTimeoutTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.like = Path(folder.name) / 'like.webm'
        self.output = Path(folder.name) / 'filler.webm'
        REAL_RUN(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc=s=64x48:r=5', '-t', '1',
                  '-c:v', 'libvpx', str(self.like)], check=True, capture_output=True)

    def test_a_slow_last_frame_falls_back_to_a_black_one(self):
        with mock.patch('subprocess.run', side_effect=slow('-sseof')):
            self.assertTrue(services._make_filler('video', 1.0, self.like, self.output))
        self.assertGreater(self.output.stat().st_size, 0)

    def test_a_slow_encode_is_reported_not_raised(self):
        with mock.patch('subprocess.run', side_effect=slow('-t')):
            self.assertFalse(services._make_filler('video', 1.0, self.like, self.output))
