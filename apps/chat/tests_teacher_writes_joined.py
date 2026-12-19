"""O'qituvchi guruhiga qo'shilgan HAR QANDAY o'quvchiga yoza oladi (2026-12-05).

Avval: tasdiq talab qiladigan havola orqali kirgan (PENDING) o'quvchiga chat ochilmasdi, o'quvchi oldin so'rov yuborgan
bo'lsa esa o'qituvchining xabari "Chat hali ochiq emas" deb rad etilardi.
"""
from django.test import TestCase
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.chat import contacts, services
from apps.chat.models import ChatRoom
from apps.lessons import services as lesson_services
from apps.lessons.models import Course, Enrollment


def make(username, role):
    user = User(username=username, role=role, is_approved=True)
    user.set_password('StrongPass123!')
    user.save()
    return user


class TeacherWritesToJoinedStudentTests(TestCase):
    def setUp(self):
        self.teacher = make('tw_t', User.Role.TEACHER)
        self.student = make('tw_s', User.Role.STUDENT)
        self.course = Course.objects.create(teacher=self.teacher, title='Ingliz tili', invite_code='ABC123')

    def join(self, requires_approval):
        self.course.invite_requires_approval = requires_approval
        self.course.save()
        with self.captureOnCommitCallbacks(execute=True):
            return lesson_services.join_by_code(student=self.student, code='ABC123')

    def write(self, room_id, text='Salom'):
        with self.captureOnCommitCallbacks(execute=True):
            return services.send_message(user=self.teacher, room_id=room_id, text=text)

    def test_student_waiting_for_approval_can_be_written_to(self):
        self.assertEqual(self.join(requires_approval=True)['status'], 'pending')
        self.assertEqual(contacts.can_message(self.teacher, self.student), contacts.WRITE)
        with self.captureOnCommitCallbacks(execute=True):
            room = services.open_direct(teacher=self.teacher, user_id=str(self.student.id))
        self.assertEqual(room.direct_status, ChatRoom.DirectStatus.ACTIVE)
        self.assertEqual(self.write(room.id).text, 'Salom')

    def test_link_joined_student_can_be_written_to(self):
        self.assertEqual(self.join(requires_approval=False)['status'], 'joined')
        with self.captureOnCommitCallbacks(execute=True):
            room = services.open_direct(teacher=self.teacher, user_id=str(self.student.id))
        self.assertEqual(self.write(room.id).text, 'Salom')

    def test_teacher_reply_opens_the_students_pending_request(self):
        with self.captureOnCommitCallbacks(execute=True):
            room = services.request_direct(student=self.student, teacher_ref=str(self.teacher.id))
        self.join(requires_approval=False)
        self.assertEqual(room.direct_status, ChatRoom.DirectStatus.PENDING)
        self.write(room.id)
        room.refresh_from_db()
        self.assertEqual(room.direct_status, ChatRoom.DirectStatus.ACTIVE)
        services.send_message(user=self.student, room_id=room.id, text='Rahmat')  # endi o'quvchi ham yoza oladi

    def test_spam_chat_stays_closed_even_for_the_teacher(self):
        Enrollment.objects.create(course=self.course, student=self.student, status=Enrollment.Status.DECLINED)
        self.assertEqual(contacts.can_message(self.teacher, self.student), contacts.WRITE)  # 2026-12-19: istalgan o'quvchiga
        room = ChatRoom.objects.create(kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student,
                                       direct_status=ChatRoom.DirectStatus.SPAM)
        with self.assertRaises(PermissionDenied):
            self.write(room.id)
        self.assertEqual(contacts.can_message(self.teacher, self.student), contacts.NONE)

    def test_student_cannot_force_open_a_pending_chat(self):
        with self.captureOnCommitCallbacks(execute=True):
            room = services.request_direct(student=self.student, teacher_ref=str(self.teacher.id))
        with self.assertRaises(PermissionDenied):
            services.send_message(user=self.student, room_id=room.id, text='Yana')
        room.refresh_from_db()
        self.assertEqual(room.direct_status, ChatRoom.DirectStatus.PENDING)
