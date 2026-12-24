import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import ParentChildLink, User
from apps.lessons.models import Course, Enrollment, Lesson


def upload(name='darslik.pdf', size=100):
    return SimpleUploadedFile(name, b'x' * size, content_type='application/octet-stream')


def make(name, role, **extra):
    return User.objects.create_user(username=name, password='x', role=role, **extra)


class MaterialTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.teacher = make('m_t', 'teacher', is_approved=True)
        self.other_teacher = make('m_t2', 'teacher', is_approved=True)
        self.student = make('m_s', 'student')
        self.outsider = make('m_o', 'student')
        self.parent = make('m_p', 'parent')
        self.course = Course.objects.create(teacher=self.teacher, title='Algebra', subject='math')
        Enrollment.objects.create(course=self.course, student=self.student, status='approved')
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status='approved')

    def api(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def post(self, user=None, **extra):
        data = {'course': str(self.course.id), 'file': upload(), **extra}
        return self.api(user or self.teacher).post('/api/v1/materials/', data, format='multipart')

    def test_a_long_title_is_refused_not_cut(self):
        self.assertEqual(self.post(title='x' * 201).status_code, 400)
        self.assertEqual(self.post(title='x' * 200).status_code, 201)

    def post_in_lesson(self, **extra):
        """Dars papkasiga yuklaydi ."""
        from django.utils import timezone

        if not hasattr(self, '_folder_lesson'):
            self._folder_lesson = Lesson.objects.create(course=self.course, title='Dars', starts_at=timezone.now(), status='finished')
        return self.post(lesson=str(self._folder_lesson.id), **extra)

    def test_teacher_uploads_and_title_defaults_to_file_name(self):
        response = self.post()
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual((data['title'], data['kind'], data['size'], data['name']), ('darslik', 'pdf', 100, 'darslik.pdf'))
        self.assertEqual(data['url'], f"/api/v1/materials/{data['id']}/file/")

    def test_only_course_teacher_can_upload(self):
        self.assertEqual(self.post(self.other_teacher).status_code, 403)
        self.assertEqual(self.post(self.student).status_code, 403)

    def test_bad_extension_and_big_file_rejected(self):
        self.assertEqual(self.post(file=upload('virus.exe')).status_code, 400)
        from apps.materials import services

        old = services.MAX_SIZE_MB
        services.MAX_SIZE_MB = 0
        try:
            self.assertEqual(self.post(file=upload('big.pdf', 10)).status_code, 400)
        finally:
            services.MAX_SIZE_MB = old

    def test_visibility_student_parent_teacher_yes_outsider_no(self):
        self.post_in_lesson(title='Algebra 1')
        self.post_in_lesson(file=upload('a.mp3'), title='Audio')
        for user, count in ((self.teacher, 2), (self.student, 2), (self.parent, 2), (self.outsider, 0)):
            data = self.api(user).get('/api/v1/materials/').json()
            self.assertEqual(len(data['results']), count, user.username)

    def test_filters(self):
        self.post_in_lesson(title='Algebra 1')
        self.post_in_lesson(file=upload('a.mp3'), title='Audio')
        api = self.api(self.student)
        self.assertEqual(len(api.get(f'/api/v1/materials/?course={self.course.id}&kind=audio').json()['results']), 1)
        self.assertEqual(len(api.get('/api/v1/materials/?search=algebra').json()['results']), 1)

    def test_download_permissions(self):
        material_id = self.post_in_lesson().json()['id']
        self.assertEqual(self.api(self.student).get(f'/api/v1/materials/{material_id}/file/').status_code, 200)
        self.assertEqual(self.api(self.outsider).get(f'/api/v1/materials/{material_id}/file/').status_code, 403)

    def test_the_general_folder_is_open_to_course_students_and_parents(self):
        """2026-12-24: "Umumiy" papka (darssiz fayllar) guruh o'quvchisi va ota-onasiga ham ochiq. Guruhda bo'lmagan yoki hali
        tasdiqlanmagan o'quvchiga yopiq."""
        general_id = self.post(title='Umumiy fayl').json()['id']
        lesson_id = self.post_in_lesson(title='Dars fayli').json()['id']
        pending = make('m_pending', 'student')
        Enrollment.objects.create(course=self.course, student=pending, status='pending')
        for user in (self.teacher, self.student, self.parent):
            api = self.api(user)
            ids = {m['id'] for m in api.get('/api/v1/materials/').json()['results']}
            self.assertEqual(ids, {general_id, lesson_id}, user.username)
            general = api.get(f'/api/v1/materials/?course={self.course.id}&lesson=general').json()['results']
            self.assertEqual([m['id'] for m in general], [general_id], user.username)
            self.assertEqual(len(api.get('/api/v1/materials/?search=Umumiy').json()['results']), 1, user.username)
            self.assertEqual(api.get(f'/api/v1/materials/{general_id}/file/').status_code, 200, user.username)
        for user in (self.outsider, pending, self.other_teacher):
            api = self.api(user)
            self.assertEqual(api.get(f'/api/v1/materials/?course={self.course.id}').json()['results'], [], user.username)
            self.assertEqual(api.get(f'/api/v1/materials/{general_id}/file/').status_code, 403, user.username)

    def test_delete_only_by_teacher(self):
        material_id = self.post().json()['id']
        self.assertEqual(self.api(self.student).delete(f'/api/v1/materials/{material_id}/').status_code, 403)
        self.assertEqual(self.api(self.teacher).delete(f'/api/v1/materials/{material_id}/').status_code, 204)
        self.assertEqual(self.api(self.teacher).get('/api/v1/materials/').json()['count'], 0)


class MaterialLessonFolderTests(MaterialTests):
    """2026-11-10: Guruh -> darslar -> fayllar tuzilmasi; video yozuv va doska PDF'i dars papkasida alohida elementlar."""

    def setUp(self):
        super().setUp()
        from datetime import timedelta

        from django.utils import timezone

        now = timezone.now()
        self.lesson1 = Lesson.objects.create(course=self.course, title='1-dars', starts_at=now - timedelta(days=2), status='finished')
        self.lesson2 = Lesson.objects.create(course=self.course, title='2-dars', starts_at=now - timedelta(days=1), status='finished')
        self.empty_lesson = Lesson.objects.create(course=self.course, title='3-dars', starts_at=now + timedelta(days=1), status='scheduled')

    def test_upload_into_a_lesson_and_general_folder(self):
        inside = self.post(lesson=str(self.lesson1.id)).json()
        general = self.post(title='Umumiy fayl').json()
        self.assertEqual((inside['lesson_id'], general['lesson_id']), (str(self.lesson1.id), None))
        api = self.api(self.student)
        self.assertEqual([m['id'] for m in api.get(f'/api/v1/materials/?lesson={self.lesson1.id}').json()['results']], [inside['id']])
        self.assertEqual([m['id'] for m in api.get('/api/v1/materials/?lesson=general').json()['results']], [general['id']])
        teacher_api = self.api(self.teacher)
        self.assertEqual([m['id'] for m in teacher_api.get('/api/v1/materials/?lesson=general').json()['results']], [general['id']])

    def test_lesson_must_belong_to_the_course(self):
        other = Course.objects.create(teacher=self.teacher, title='Boshqa')
        foreign = Lesson.objects.create(course=other, title='x', starts_at=self.lesson1.starts_at)
        self.assertEqual(self.post(lesson=str(foreign.id)).status_code, 400)
        self.assertEqual(self.post(lesson='not-a-uuid').status_code, 400)

    def test_course_and_lesson_listings_with_counts(self):
        from apps.board.models import BoardSheet
        from apps.lessons.models import LessonRecording

        self.post(lesson=str(self.lesson1.id))
        self.post(lesson=str(self.lesson1.id), file=upload('b.mp3'))
        self.post()  # umumiy
        BoardSheet.objects.create(lesson=self.lesson2, index=0, strokes=[{'id': 's', 'points': [[1, 1]], 'color': '#000', 'width': 2}])
        LessonRecording.objects.create(lesson=self.lesson2, status='completed', file_name='r.webm')
        courses = self.api(self.student).get('/api/v1/materials/courses/').json()
        self.assertEqual([(c['title'], c['file_count']) for c in courses], [('Algebra', 5)])  # 2 dars fayli + "Umumiy" + video yozuv + doska
        teacher_courses = self.api(self.teacher).get('/api/v1/materials/courses/').json()
        self.assertEqual([(c['title'], c['file_count']) for c in teacher_courses], [('Algebra', 5)])
        body = self.api(self.student).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()
        self.assertEqual(body['general'], {'available': True, 'file_count': 1})
        teacher_body = self.api(self.teacher).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()
        self.assertEqual(teacher_body['general'], {'available': True, 'file_count': 1})
        rows = {r['title']: r for r in body['lessons']}
        self.assertEqual(set(rows), {'1-dars', '2-dars'})  # bo'sh dars o'quvchiga ko'rinmaydi
        self.assertEqual((rows['1-dars']['file_count'], rows['1-dars']['has_recording'], rows['1-dars']['has_board']), (2, False, False))
        self.assertEqual((rows['1-dars']['upload_count'], rows['2-dars']['upload_count']), (2, 0))
        self.assertEqual((rows['2-dars']['file_count'], rows['2-dars']['has_recording'], rows['2-dars']['has_board']), (2, True, True))  # video yozuv + doska ham fayl sifatida
        # o'qituvchi hamma darsni ko'radi (yuklash uchun), ota-ona ham o'quvchi kabi
        teacher_rows = self.api(self.teacher).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()['lessons']
        self.assertEqual({r['title'] for r in teacher_rows}, {'1-dars', '2-dars', '3-dars'})
        self.assertEqual(len(self.api(self.parent).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()['lessons']), 2)
        self.assertEqual(self.api(self.outsider).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').status_code, 403)

    def test_course_folder_counts_recordings_and_boards_like_the_lesson_list(self):
        from datetime import timedelta

        from django.utils import timezone

        from apps.board.models import BoardSheet
        from apps.lessons.models import LessonRecording

        stroke = [{'id': 's', 'points': [[1, 1]], 'color': '#000', 'width': 2}]
        now = timezone.now()
        # 1-dars: tayyor yozuv + 2 ta doska varag'i (dars 1 deb sanaladi); 2-dars: yozuv hali birlashmoqda, doska bo'sh varaq
        LessonRecording.objects.create(lesson=self.lesson1, status='completed', file_name='r.webm')
        BoardSheet.objects.create(lesson=self.lesson1, index=0, strokes=stroke)
        BoardSheet.objects.create(lesson=self.lesson1, index=1, strokes=stroke)
        LessonRecording.objects.create(lesson=self.lesson2, status='merging', file_name='r.webm')
        BoardSheet.objects.create(lesson=self.lesson2, index=0, strokes=[])
        # bekor qilingan va o'chirilgan darslar sanalmaydi
        cancelled = Lesson.objects.create(course=self.course, title='x', starts_at=now, status='cancelled')
        deleted = Lesson.objects.create(course=self.course, title='y', starts_at=now - timedelta(days=3), status='finished', is_deleted=True)
        for lesson in (cancelled, deleted):
            LessonRecording.objects.create(lesson=lesson, status='completed', file_name='r.webm')
            BoardSheet.objects.create(lesson=lesson, index=0, strokes=stroke)
        # boshqa guruh sonlarga aralashmaydi
        other = Course.objects.create(teacher=self.teacher, title='Boshqa')
        LessonRecording.objects.create(lesson=Lesson.objects.create(course=other, title='z', starts_at=now, status='finished'), status='completed', file_name='r.webm')

        def counts(user):
            rows = {c['title']: c for c in self.api(user).get('/api/v1/materials/courses/').json()}
            return rows['Algebra']['recording_count'], rows['Algebra']['board_count'], rows['Algebra']['file_count']

        self.assertEqual(counts(self.teacher), (2, 1, 3))   # o'qituvchi: yozuvi bor har dars (birlashayotgani ham); file_count = 2 video + 1 doska
        self.assertEqual(counts(self.student), (1, 1, 2))   # o'quvchi: faqat tayyor yozuv
        self.assertEqual(counts(self.parent), (1, 1, 2))
        recording_done = LessonRecording.objects.get(lesson=self.lesson2)
        recording_done.status = 'completed'
        recording_done.save()
        self.assertEqual(counts(self.student)[0], 2)
        # fayl yuklash `file_count` ni oshiradi, video/doska sonlariga ta'sir qilmaydi
        self.post(lesson=str(self.lesson1.id))
        self.assertEqual(counts(self.student), (2, 1, 4))  # 1 yuklangan + 2 video + 1 doska
        # guruh ichidagi dars ro'yxati bilan mos
        rows = self.api(self.student).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()['lessons']
        self.assertEqual((sum(r['has_recording'] for r in rows), sum(r['has_board'] for r in rows)), (2, 1))

    def test_unfinished_recording_is_hidden_from_students_but_visible_to_teacher(self):
        from apps.lessons.models import LessonRecording

        LessonRecording.objects.create(lesson=self.lesson1, status='merging', file_name='r.webm')
        student = self.api(self.student).get(f'/api/v1/materials/lessons/{self.lesson1.id}/').json()
        teacher = self.api(self.teacher).get(f'/api/v1/materials/lessons/{self.lesson1.id}/').json()
        self.assertIsNone(student['recording'])
        self.assertEqual(teacher['recording']['status'], 'merging')

    def test_empty_recording_without_any_file_is_not_counted_or_shown_to_the_teacher(self):
        """Fayli yo'q yozuv (kutilmoqda/xatolik, audio ham video ham yo'q) ochilmaydi — video sifatida sanalmaydi (2026-11-29)."""
        from apps.lessons.models import LessonRecording

        LessonRecording.objects.create(lesson=self.lesson1, status='failed', error='Yozuv fayli yaratilmadi')
        LessonRecording.objects.create(lesson=self.lesson2, status='pending')
        course = {c['title']: c for c in self.api(self.teacher).get('/api/v1/materials/courses/').json()}['Algebra']
        self.assertEqual(course['recording_count'], 0)
        rows = self.api(self.teacher).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()['lessons']
        self.assertFalse(any(r['has_recording'] for r in rows))
        folder = self.api(self.teacher).get(f'/api/v1/materials/lessons/{self.lesson1.id}/').json()
        self.assertIsNone(folder['recording'])
        self.assertEqual(folder['file_count'], len(folder['files']))
        # faqat audio/video bo'lagi bor (yozilmoqda) yozuv esa sanaladi
        LessonRecording.objects.filter(lesson=self.lesson2).update(status='recording', audio_file_name='a.webm')
        course = {c['title']: c for c in self.api(self.teacher).get('/api/v1/materials/courses/').json()}['Algebra']
        self.assertEqual(course['recording_count'], 1)

    def test_lesson_folder_lists_files_recording_and_board_links(self):
        from apps.board.models import BoardSheet
        from apps.lessons.models import LessonRecording

        material = self.post(lesson=str(self.lesson2.id)).json()
        BoardSheet.objects.create(lesson=self.lesson2, index=0, strokes=[{'id': 's', 'points': [[1, 1], [9, 9]], 'color': '#000', 'width': 2}])
        LessonRecording.objects.create(lesson=self.lesson2, status='completed', file_name='r.webm')
        body = self.api(self.parent).get(f'/api/v1/materials/lessons/{self.lesson2.id}/').json()
        self.assertEqual([f['id'] for f in body['files']], [material['id']])
        self.assertEqual(body['recording'], {'status': 'completed', 'info_url': f'/api/v1/lessons/{self.lesson2.id}/recording/'})
        self.assertEqual(body['board'], {'pdf_url': f'/api/v1/materials/lessons/{self.lesson2.id}/board.pdf'})
        self.assertEqual(self.api(self.outsider).get(f'/api/v1/materials/lessons/{self.lesson2.id}/').status_code, 403)
        pdf = self.api(self.parent).get(body['board']['pdf_url'])
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf['Content-Type'], 'application/pdf')


class MaterialChatFilesTests(MaterialTests):
    """2026-11-25: guruh chatiga yuborilgan fayllar ("Umumiy" papka) ham songa va ro'yxatga kiradi (`source: "chat"`)."""

    def setUp(self):
        super().setUp()
        from apps.chat import services as chat_services

        self.chat = chat_services
        self.room = chat_services.ensure_course_room(self.course)

    def send(self, name='kitob.pdf', content=b'%PDF-1.4 x', user=None, **extra):
        return self.chat.send_message(
            user=user or self.teacher, room_id=self.room.id, upload=SimpleUploadedFile(name, content), **extra)

    def folders(self, user):
        return {row['title']: row for row in self.api(user).get('/api/v1/materials/courses/').json()}

    def test_chat_documents_are_counted_with_uploaded_files(self):
        self.post(title='Yuklangan')
        self.send()
        self.send('nota.docx', b'docx-bytes', user=self.student)
        self.assertEqual(self.folders(self.teacher)['Algebra']['file_count'], 3)
        body = self.api(self.teacher).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()
        self.assertEqual(body['general']['file_count'], 3)
        # o'quvchi hammasini, ota-ona faqat yuklanganini ko'radi (guruh chati ota-onaga yopiq)
        for user, count in ((self.student, 3), (self.parent, 1)):
            self.assertEqual(self.folders(user)['Algebra']['file_count'], count, user.username)
            body = self.api(user).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()
            self.assertEqual(body['general'], {'available': True, 'file_count': count}, user.username)

    def test_list_includes_chat_files_in_general_and_not_in_a_lesson_folder(self):
        lesson = Lesson.objects.create(course=self.course, title='1-dars', starts_at=timezone_now(), status='finished')
        self.post(title='Yuklangan')
        self.send()
        seen = self.api(self.student).get(f'/api/v1/materials/?course={self.course.id}&lesson=general').json()['results']
        self.assertEqual({row['source'] for row in seen}, {'upload', 'chat'})
        for row in seen:
            self.assertEqual(self.api(self.student).get(row['url']).status_code, 200, row['source'])
        parent_rows = self.api(self.parent).get(f'/api/v1/materials/?course={self.course.id}&lesson=general').json()['results']
        self.assertEqual({row['source'] for row in parent_rows}, {'upload'})
        api = self.api(self.teacher)
        rows = api.get(f'/api/v1/materials/?course={self.course.id}&lesson=general').json()['results']
        self.assertEqual({row['source'] for row in rows}, {'upload', 'chat'})
        chat = next(row for row in rows if row['source'] == 'chat')
        self.assertEqual((chat['name'], chat['kind'], chat['lesson_id']), ('kitob.pdf', 'pdf', None))
        self.assertTrue(chat['url'].startswith('/api/v1/chat/attachments/'))
        self.assertEqual(api.get(chat['url']).status_code, 200)  # shu havola bilan yuklab olinadi
        self.assertEqual(api.get(f'/api/v1/materials/?lesson={lesson.id}').json()['count'], 0)
        self.assertEqual(len(api.get(f'/api/v1/materials/?course={self.course.id}&kind=pdf').json()['results']), 2)
        self.assertEqual(len(api.get('/api/v1/materials/?search=kitob').json()['results']), 1)

    def test_only_documents_from_users_count(self):
        self.send('rasm.png', _png())
        self.send('ovoz.webm', b'webm-bytes', message_type='voice', duration=3)
        self.send('matn.txt', b'hello')
        self.chat.send_message(user=self.teacher, room_id=self.room.id, text='salom')
        self.assertEqual(self.folders(self.teacher)['Algebra']['file_count'], 1)  # faqat matn.txt

    def test_deleted_message_and_system_board_pdf_are_not_counted(self):
        message = self.send()
        self.assertEqual(self.folders(self.teacher)['Algebra']['file_count'], 1)
        from django.utils import timezone

        message.deleted_at = timezone.now()
        message.save(update_fields=['deleted_at'])
        self.assertEqual(self.folders(self.teacher)['Algebra']['file_count'], 0)
        system = self.send(name='doska_x.pdf')
        system.kind = 'system'
        system.save(update_fields=['kind'])
        self.assertEqual(self.folders(self.teacher)['Algebra']['file_count'], 0)

    def test_parent_and_outsider_do_not_see_chat_files(self):
        self.send()
        self.assertEqual(self.folders(self.parent)['Algebra']['file_count'], 0)  # ota-ona chatni ko'ra olmaydi
        self.assertEqual(self.api(self.parent).get('/api/v1/materials/').json()['count'], 0)
        self.assertEqual(self.api(self.outsider).get('/api/v1/materials/').json()['count'], 0)


def timezone_now():
    from django.utils import timezone

    return timezone.now()


def _png():
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new('RGB', (2, 2)).save(buffer, 'PNG')
    return buffer.getvalue()


class MaterialCourseOrderTests(MaterialTests):
    def test_groups_list_is_newest_first(self):
        newer = Course.objects.create(teacher=self.teacher, title='Aaa yangi', subject='math')
        titles = [row['title'] for row in self.api(self.teacher).get('/api/v1/materials/courses/').json()]
        self.assertEqual(titles, [newer.title, 'Algebra'])  # nom bo'yicha emas: yangi guruh birinchi


class LessonFolderTotalTests(MaterialLessonFolderTests):
    def test_lesson_folder_detail_counts_recording_and_board_as_files_too(self):
        from apps.board.models import BoardSheet
        from apps.lessons.models import LessonRecording

        self.post(lesson=str(self.lesson2.id))
        LessonRecording.objects.create(lesson=self.lesson2, status='completed', file_name='r.webm')
        BoardSheet.objects.create(lesson=self.lesson2, index=0, strokes=[{'id': 's', 'points': [[1, 1]], 'color': '#000', 'width': 2}])
        body = self.api(self.student).get(f'/api/v1/materials/lessons/{self.lesson2.id}/').json()
        self.assertEqual((len(body['files']), body['file_count']), (1, 3))  # 1 yuklangan + video yozuv + doska
        empty = self.api(self.teacher).get(f'/api/v1/materials/lessons/{self.empty_lesson.id}/').json()
        self.assertEqual(empty['file_count'], 0)


class CourseCardMatchesLessonFoldersTests(MaterialLessonFolderTests):
    def test_course_file_count_equals_general_plus_all_lesson_folders(self):
        from apps.board.models import BoardSheet
        from apps.lessons.models import LessonRecording

        self.post()  # umumiy
        self.post(lesson=str(self.lesson1.id))
        LessonRecording.objects.create(lesson=self.lesson1, status='completed', file_name='r.webm')
        BoardSheet.objects.create(lesson=self.lesson2, index=0, strokes=[{'id': 's', 'points': [[1, 1]], 'color': '#000', 'width': 2}])
        for user in (self.teacher, self.student):
            card = {c['title']: c for c in self.api(user).get('/api/v1/materials/courses/').json()}['Algebra']['file_count']
            body = self.api(user).get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()
            self.assertEqual(card, body['general']['file_count'] + sum(r['file_count'] for r in body['lessons']), user.username)
            self.assertEqual(card, 4, user.username)  # 1 umumiy + 1 dars fayli + 1 video + 1 doska


class MaterialMonthTests(MaterialTests):
    """Oyma-oy ro'yxat (2026-12-18): `months` xulosasi va `?month=YYYY-MM` filtri."""

    def test_months_summary_and_month_filter(self):
        from datetime import datetime, timezone as dt_tz

        for day, month in ((10, 12), (20, 12), (5, 1)):
            year = 2026 if month == 12 else 2027
            Lesson.objects.create(course=self.course, starts_at=datetime(year, month, day, 10, 0, tzinfo=dt_tz.utc), duration_min=45)
        url = f'/api/v1/materials/courses/{self.course.id}/lessons/'
        body = self.api(self.teacher).get(url).json()
        self.assertEqual([(m['month'], m['lesson_count']) for m in body['months']], [('2026-12', 2), ('2027-01', 1)])
        self.assertEqual(len(body['lessons']), 3)
        filtered = self.api(self.teacher).get(url + '?month=2026-12').json()
        self.assertEqual(len(filtered['lessons']), 2)
        self.assertEqual(len(filtered['months']), 2)  # xulosa filtrga bog'liq emas
        self.assertEqual(self.api(self.teacher).get(url + '?month=2026-13').status_code, 400)


class BoardBeforeLessonTests(TestCase):
    """Doskani o'quvchi va ota-ona faqat boshlangan yoki tugagan darsda ko'radi — materiallar orqali ham (boshqa eshik emas)."""

    api, post = MaterialTests.api, MaterialTests.post

    def setUp(self):
        MaterialTests.setUp(self)  # o'qituvchi, o'quvchi, ota-ona va guruh (testlari meros olinmaydi)
        from django.utils import timezone

        from apps.board.models import BoardSheet

        self.lesson = Lesson.objects.create(course=self.course, title='Ertangi dars', starts_at=timezone.now(), status='scheduled')
        BoardSheet.objects.create(lesson=self.lesson, index=0, strokes=[
            {'id': 's', 'points': [[1, 1], [9, 9]], 'color': '#000', 'width': 2},
        ])
        self.post(lesson=str(self.lesson.id))  # o'quvchi darsni ro'yxatda ko'rishi uchun fayl ham bor

    def view(self, user):
        api = self.api(user)
        folder = api.get(f'/api/v1/materials/lessons/{self.lesson.id}/').json()
        row = api.get(f'/api/v1/materials/courses/{self.course.id}/lessons/').json()['lessons'][0]
        card = api.get('/api/v1/materials/courses/').json()[0]
        pdf = api.get(f'/api/v1/materials/lessons/{self.lesson.id}/board.pdf').status_code
        return (folder['board'] is not None, row['has_board'], card['board_count'], pdf)

    def set_status(self, status):
        Lesson.objects.filter(pk=self.lesson.pk).update(status=status)

    def test_prepared_board_is_hidden_until_the_lesson_starts(self):
        for user in (self.student, self.parent):
            with self.subTest(user=user.username):
                self.assertEqual(self.view(user), (False, False, 0, 403))
        self.assertEqual(self.view(self.teacher), (True, True, 1, 200))

    def test_board_opens_for_live_and_finished_lessons(self):
        for status in ('live', 'finished'):
            self.set_status(status)
            for user in (self.student, self.parent):
                with self.subTest(status=status, user=user.username):
                    self.assertEqual(self.view(user), (True, True, 1, 200))

    def test_student_removed_from_a_live_lesson_cannot_take_its_board(self):
        from apps.lessons.models import LessonBan

        self.set_status('live')
        LessonBan.objects.create(lesson=self.lesson, student=self.student, banned_by=self.teacher)
        self.assertEqual(self.view(self.student), (False, False, 0, 403))
        self.set_status('finished')  # dars tugagach doska materiallarda ochiladi (board bilan bir xil qoida)
        self.assertEqual(self.view(self.student), (True, True, 1, 200))
