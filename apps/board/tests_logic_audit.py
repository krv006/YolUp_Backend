"""Doska mantig'i: chizish huquqi, eskirgan PDF, parallel ochish; tasdig'i olingan o'qituvchi (2026-12-22 tekshiruvi)."""
import os
import threading
import time

from django.db import connection
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.lessons.models import Course, Enrollment, Lesson, LessonBan
from apps.materials import services as materials

from . import services
from .models import BoardGrant, BoardSheet
from .tests import STROKE, make


class Base:
    def setUp(self):
        self.teacher, self.student = make('bl_t', User.Role.TEACHER), make('bl_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='K', subject='math')
        self.enrollment = Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.APPROVED)
        self.lesson = Lesson.objects.create(
            course=self.course, starts_at=timezone.now(), duration_min=45, status=Lesson.Status.LIVE, room_name='r')

    def draw(self, user=None):
        return services.add_stroke(user=user or self.student, lesson_id=self.lesson.id, sheet_index=0, stroke=STROKE)


class DrawPermissionTests(Base, TestCase):
    def setUp(self):
        super().setUp()
        BoardGrant.objects.create(lesson=self.lesson, student=self.student)

    def test_a_granted_student_draws_during_the_lesson(self):
        self.assertTrue(self.draw()['id'])

    def test_the_grant_ends_when_the_student_leaves_the_group(self):
        self.enrollment.delete()
        with self.assertRaises(PermissionDenied):
            self.draw()

    def test_the_grant_ends_with_the_lesson_but_the_teacher_can_still_edit(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=Lesson.Status.FINISHED)
        with self.assertRaises(PermissionDenied):
            self.draw()
        self.assertTrue(self.draw(self.teacher)['id'])

    def test_a_banned_student_cannot_draw(self):
        LessonBan.objects.create(lesson=self.lesson, student=self.student, banned_by=self.teacher)
        with self.assertRaises(PermissionDenied):
            self.draw()

    def test_only_a_member_of_the_group_can_be_granted(self):
        with self.assertRaises(NotFound):
            services.grant_draw(teacher=self.teacher, lesson_id=self.lesson.id, student_id=make('bl_x', User.Role.STUDENT).id)


class FreshPdfTests(Base, TestCase):
    def test_the_pdf_is_rebuilt_after_the_board_changes(self):
        self.draw(self.teacher)
        path = services.pdf_file(user=self.teacher, lesson_id=self.lesson.id)
        self.addCleanup(path.unlink, missing_ok=True)
        old = time.time() - 600
        for read in (services.pdf_file, materials.board_pdf_for):
            os.utime(path, (old, old))  # fayl 10 daqiqa oldin yasalgan, doska esa hozir o'zgardi
            self.draw(self.teacher)
            self.assertGreater(read(user=self.teacher, lesson_id=self.lesson.id).stat().st_mtime, old + 60)

    def test_an_unchanged_board_reuses_the_file(self):
        self.draw(self.teacher)
        path = services.pdf_file(user=self.teacher, lesson_id=self.lesson.id)
        self.addCleanup(path.unlink, missing_ok=True)
        before = path.stat().st_mtime_ns
        self.assertEqual(services.pdf_file(user=self.teacher, lesson_id=self.lesson.id).stat().st_mtime_ns, before)


class RevokedTeacherTests(Base, TestCase):
    """Admin tasdig'ini olib qo'ygan o'qituvchi hech qaysi yo'l bilan ishlay olmaydi."""

    def test_materials_and_search_are_closed(self):
        User.objects.filter(pk=self.teacher.pk).update(is_approved=False)
        client = APIClient()
        client.force_authenticate(User.objects.get(pk=self.teacher.pk))
        for path in ('/api/v1/materials/', '/api/v1/materials/courses/', f'/api/v1/materials/courses/{self.course.id}/lessons/',
                     '/api/v1/search/?q=ab', '/api/v1/auth/users/search/?q=ab'):
            self.assertEqual(client.get(path).status_code, 403, path)

    def test_everyone_else_still_reads_materials(self):
        for user in (self.teacher, self.student, make('bl_p', User.Role.PARENT), make('bl_a', User.Role.ADMIN)):
            client = APIClient()
            client.force_authenticate(user)
            self.assertEqual(client.get('/api/v1/materials/courses/').status_code, 200, user.role)
            self.assertEqual(client.get('/api/v1/search/?q=ab').status_code, 200, user.role)


class ParallelOpenTests(Base, TransactionTestCase):
    """Dars boshida hamma doskani birdan ochadi: birinchi sahifa bir marta yaratiladi, hech kim xato olmaydi."""

    @skipUnlessDBFeature('has_select_for_update')
    def test_opening_and_adding_sheets_together(self):
        for fn in (lambda: services.get_board(user=self.student, lesson_id=self.lesson.id),
                   lambda: services.add_sheet(user=self.teacher, lesson_id=self.lesson.id)):
            barrier, errors = threading.Barrier(8), []

            def work():
                try:
                    barrier.wait()
                    fn()
                except APIException:
                    pass
                except Exception as exc:  # noqa: BLE001
                    errors.append(exc)
                finally:
                    connection.close()

            threads = [threading.Thread(target=work) for _i in range(8)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(errors, [])
        self.assertEqual(BoardSheet.objects.filter(lesson=self.lesson).count(), 9)
