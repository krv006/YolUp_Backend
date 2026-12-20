"""Chat ruxsatlari (3), qidiruv (4), spam/shikoyat (5) va rollar yorlig'i (6) — 2026-11-10 qoidalari."""
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import ParentChildLink, User
from apps.chat import services
from apps.chat.models import ChatRoom, Message, SpamReport
from apps.lessons.models import Course, Enrollment
from apps.notifications.models import NotificationRecipient


def make(username, role, **extra):
    user = User(username=username, role=role, is_approved=True, **extra)
    user.set_password('x')
    user.save()
    return user


class BaseChatRules(APITestCase):
    def setUp(self):
        self.teacher = make('c_t', User.Role.TEACHER, first_name='Ustoz')
        self.other_teacher = make('c_t2', User.Role.TEACHER, first_name='Boshqa')
        self.student = make('c_s', User.Role.STUDENT, first_name='Aziz', phone='+998901112233')
        self.classmate = make('c_s2', User.Role.STUDENT, first_name='Aziza')
        self.parent = make('c_p', User.Role.PARENT, first_name='Ota')
        self.stranger_parent = make('c_p2', User.Role.PARENT, first_name='Begona')
        self.admin = make('c_admin', User.Role.ADMIN)
        self.course = Course.objects.create(teacher=self.teacher, title='A')
        services.ensure_course_room(self.course)
        for s in (self.student, self.classmate):
            Enrollment.objects.create(course=self.course, student=s, status=Enrollment.Status.APPROVED)
        ParentChildLink.objects.create(parent=self.parent, student=self.student, status=ParentChildLink.Status.APPROVED)
        self.client = APIClient()

    def api(self, user):
        self.client.force_authenticate(user)
        return self.client


class DirectRulesTests(BaseChatRules):
    def test_teacher_opens_chat_with_own_student_without_request(self):
        r = self.api(self.teacher).post('/api/v1/chat/rooms/direct/open/', {'user_id': str(self.student.id)}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['direct_status'], 'active')
        self.assertTrue(r.data['can_write'])
        # qayta chaqirilsa shu xonaning o'zi
        again = self.api(self.teacher).post('/api/v1/chat/rooms/direct/open/', {'user_id': str(self.student.id)}, format='json')
        self.assertEqual(again.data['id'], r.data['id'])

    def test_teacher_opens_chat_with_approved_parent_of_own_student(self):
        r = self.api(self.teacher).post('/api/v1/chat/rooms/direct/open/', {'user_id': str(self.parent.id)}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['direct_status'], 'active')
        # ota-ona o'z ro'yxatida uni ko'radi va yoza oladi
        rooms = self.api(self.parent).get('/api/v1/chat/rooms/').json()['results']
        self.assertEqual([x['id'] for x in rooms], [r.data['id']])
        self.assertTrue(rooms[0]['can_write'])
        self.assertEqual(rooms[0]['other_user']['role'], 'teacher')
        sent = self.api(self.parent).post(f'/api/v1/chat/rooms/{r.data["id"]}/messages/', {'text': 'Salom'}, format='json')
        self.assertEqual(sent.status_code, 201, sent.content)

    def open(self, teacher, other):
        return self.api(teacher).post('/api/v1/chat/rooms/direct/open/', {'user_id': str(other.id)}, format='json')

    def send(self, user, room_id, text='Salom'):
        return self.api(user).post(f'/api/v1/chat/rooms/{room_id}/messages/', {'text': text}, format='json').status_code

    def test_teacher_writes_to_any_student_parent_and_teacher_and_they_answer(self):
        outsider = make('c_out', User.Role.STUDENT)  # guruhda emas
        for other in (outsider, self.stranger_parent, self.other_teacher):
            r = self.open(self.teacher, other)
            self.assertEqual((r.status_code, r.data['direct_status'], r.data['can_write']), (200, 'active', True), other.username)
            self.assertEqual((self.send(self.teacher, r.data['id']), self.send(other, r.data['id'])), (201, 201), other.username)
            row = self.api(other).get('/api/v1/auth/users/search/', {'q': 'c_t'}).json()[0]
            self.assertEqual((row['username'], row['can_message'], row['room_id']), ('c_t', 'write', r.data['id']))

    def test_admin_unapproved_teacher_and_self_are_refused(self):
        waiting = make('c_wait', User.Role.TEACHER)
        User.objects.filter(pk=waiting.pk).update(is_approved=False)
        for other in (self.admin, waiting, self.teacher):
            self.assertEqual(self.open(self.teacher, other).status_code, 403, other.username)

    def test_two_teachers_share_one_room_and_only_the_blocker_reopens_it(self):
        room_id = self.open(self.teacher, self.other_teacher).data['id']
        self.assertEqual(self.open(self.other_teacher, self.teacher).data['id'], room_id)
        self.assertEqual(ChatRoom.objects.filter(kind='direct', student__role='teacher').count(), 1)
        respond = '/api/v1/chat/rooms/direct/respond/'
        for blocker, other in ((self.other_teacher, self.teacher), (self.teacher, self.other_teacher)):
            self.assertEqual(self.api(blocker).post(respond, {'room_id': room_id, 'action': 'block'}, format='json').status_code, 200)
            self.assertEqual(self.open(other, blocker).status_code, 403)
            self.assertEqual(self.api(other).post(respond, {'room_id': room_id, 'action': 'accept'}, format='json').status_code, 403)
            self.assertEqual(self.send(other, room_id), 403)
            row = next(x for x in self.api(other).get('/api/v1/auth/users/search/', {'q': blocker.username}).json() if x['id'] == str(blocker.id))
            self.assertEqual(row['can_message'], 'none')
            self.assertEqual(self.send(blocker, room_id), 201)  # o'zi yozsa qayta ochiladi
            self.assertEqual(self.send(other, room_id), 201)

    def test_opening_notifies_the_other_side(self):
        for other in (self.other_teacher, self.stranger_parent):
            with self.captureOnCommitCallbacks(execute=True):
                self.open(self.teacher, other)
            self.assertEqual(NotificationRecipient.objects.filter(user=other, notification__kind='chat.direct_open').count(), 1)

    def test_stranger_can_report_the_teacher_as_spam(self):
        room_id = self.open(self.teacher, self.stranger_parent).data['id']
        r = self.api(self.stranger_parent).post(f'/api/v1/chat/rooms/{room_id}/report/', {'reason': 'advertising'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((self.send(self.teacher, room_id), self.open(self.teacher, self.stranger_parent).status_code), (403, 403))

    def test_student_request_goes_pending_and_teacher_accepts(self):
        r = self.api(self.student).post('/api/v1/chat/rooms/direct/request/', {'teacher': str(self.other_teacher.id)}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data['direct_status'], 'pending')
        self.assertFalse(r.data['can_write'])
        ok = self.api(self.other_teacher).post(
            '/api/v1/chat/rooms/direct/respond/', {'room_id': r.data['id'], 'action': 'accept'}, format='json',
        )
        self.assertEqual(ok.data['direct_status'], 'active')

    def test_parent_requests_only_childs_teachers(self):
        ok = self.api(self.parent).post('/api/v1/chat/rooms/direct/request/', {'teacher': str(self.teacher.id)}, format='json')
        self.assertEqual(ok.status_code, 201, ok.content)
        self.assertEqual(ok.data['direct_status'], 'active')  # farzand o'qituvchisi bilan xona tasdiqdan keyin ochiq
        no = self.api(self.parent).post('/api/v1/chat/rooms/direct/request/', {'teacher': str(self.other_teacher.id)}, format='json')
        self.assertEqual(no.status_code, 403)
        teachers = self.api(self.parent).get('/api/v1/chat/rooms/teachers/').json()
        self.assertEqual([t['username'] for t in teachers], ['c_t'])

    def test_student_cannot_write_to_student_or_parent(self):
        # so'rov faqat o'qituvchiga mavjud
        r = self.api(self.student).post('/api/v1/chat/rooms/direct/request/', {'teacher': 'c_s2'}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_group_chats_stay_closed_to_parents(self):
        room = self.course.chat_room
        self.assertEqual(self.api(self.parent).get(f'/api/v1/chat/rooms/{room.id}/messages/').status_code, 404)  # ota-onaga ko'rinmaydi


class PeopleSearchRulesTests(BaseChatRules):
    """2026-12-05 qoidasi: username — butun platformadan; ism — faqat 1:1 suhbatdoshlar orasidan; `@` ixtiyoriy."""

    def search(self, user, q):
        r = self.api(user).get('/api/v1/auth/users/search/', {'q': q})
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def direct(self, teacher, other, status=ChatRoom.DirectStatus.ACTIVE):
        return ChatRoom.objects.update_or_create(
            kind=ChatRoom.Kind.DIRECT, teacher=teacher, student=other, defaults={'direct_status': status})[0]

    def test_at_search_is_platform_wide_and_keeps_can_message(self):
        by_name = {row['username']: row for row in self.search(self.student, '@c_')}
        self.assertEqual(set(by_name), {'c_t', 'c_t2', 'c_s2', 'c_p', 'c_p2'})  # adminsiz, o'zisiz
        self.assertEqual(by_name['c_t']['can_message'], 'request')
        self.assertEqual(by_name['c_t2']['can_message'], 'request')
        self.assertEqual(by_name['c_s2']['can_message'], 'none')
        self.assertEqual(by_name['c_p']['can_message'], 'write')  # o'z kuzatuvchisi (2026-12-20)
        self.assertEqual(by_name['c_p2']['can_message'], 'none')
        # o'qituvchi begona ota-onani ham `@` bilan topadi va yoza oladi (2026-12-19)
        rows = {r['username']: r for r in self.search(self.teacher, '@c_p')}
        self.assertEqual(set(rows), {'c_p', 'c_p2'})
        self.assertEqual(rows['c_p2']['can_message'], 'write')

    def test_at_search_order_exact_then_prefix_then_contains(self):
        make('xc_t', User.Role.STUDENT)
        User.objects.filter(pk=make('c_t3', User.Role.TEACHER).pk).update(is_approved=False)
        make('c_tz', User.Role.STUDENT, is_active=False)
        names = [row['username'] for row in self.search(self.student, '@C_T')]
        self.assertEqual(names, ['c_t', 'c_t2', 'xc_t'])  # tasdiqlanmagan o'qituvchi va nofaol akkaunt yo'q

    def test_exact_username_then_partner_names_then_other_usernames(self):
        partner = make('zz_p', User.Role.STUDENT, first_name='c_t ism')  # ismida "c_t" bor suhbatdosh
        self.direct(self.teacher, partner)
        names = [row['username'] for row in self.search(self.teacher, 'c_t')]
        self.assertEqual(names[0], 'zz_p')  # o'qituvchi o'zi chiqmaydi, aniq mos yo'q: avval suhbatdosh
        self.assertLess(names.index('zz_p'), names.index('c_t2'))  # aniq mos bo'lmagan username'dan oldin
        self.assertEqual(self.search(self.student, 'C_T')[0]['username'], 'c_t')  # aniq mos username eng tepada

    def test_role_filter_finds_only_teachers(self):
        for i in range(21):
            make(f'c_a{i:02}', User.Role.STUDENT)  # 20 talik chegara o'qituvchilarni siqib chiqarmasin
        r = self.api(self.student).get('/api/v1/auth/users/search/', {'q': 'c_', 'role': 'teacher'})
        self.assertEqual([row['username'] for row in r.json()], ['c_t', 'c_t2'])
        bad = self.api(self.student).get('/api/v1/auth/users/search/', {'q': 'c_', 'role': 'admin'})
        self.assertEqual(bad.status_code, 400)

    def test_at_search_is_limited_to_twenty(self):
        for i in range(25):
            make(f'c_many{i:02}', User.Role.STUDENT)
        self.assertEqual(len(self.search(self.student, '@c_many')), 20)

    def test_name_search_only_finds_direct_partners(self):
        self.assertEqual(self.search(self.student, 'Ustoz'), [])  # suhbat yo'q
        self.assertEqual([r['username'] for r in self.search(self.student, 'c_t')],
                         [r['username'] for r in self.search(self.student, '@c_t')])  # `@` ixtiyoriy
        room = self.direct(self.teacher, self.student)
        row = self.search(self.student, 'Ustoz')[0]
        self.assertEqual((row['username'], row['room_id'], row['direct_status'], row['can_message']),
                         ('c_t', str(room.id), 'active', 'write'))
        ChatRoom.objects.filter(pk=room.pk).update(direct_status=ChatRoom.DirectStatus.PENDING)
        row = self.search(self.student, 'ustoz')[0]
        self.assertEqual((row['direct_status'], row['can_message']), ('pending', 'request'))
        ChatRoom.objects.filter(pk=room.pk).update(direct_status=ChatRoom.DirectStatus.BLOCKED)
        self.assertEqual(self.search(self.student, 'Ustoz'), [])

    def test_teacher_name_search_covers_parent_rooms(self):
        room = self.direct(self.teacher, self.parent)
        rows = self.search(self.teacher, 'Ota')
        self.assertEqual([(r['username'], r['room_id']) for r in rows], [('c_p', str(room.id))])
        self.assertEqual(self.search(self.teacher, 'Begona'), [])
        self.assertEqual(self.search(self.teacher, 'Aziz'), [])  # o'z o'quvchisi, lekin 1:1 suhbat yo'q

    def test_strangers_expose_only_name_username_avatar_role(self):
        row = next(r for r in self.search(self.classmate, '@c_s') if r['username'] == 'c_s')
        self.assertEqual(set(row), {'id', 'name', 'username', 'role', 'avatar', 'room_id', 'direct_status', 'can_message'})
        self.assertNotIn('phone', row)
        # telefon bo'yicha topilmaydi
        self.assertEqual(self.search(self.classmate, '901112233'), [])
        self.assertEqual(self.search(self.classmate, '@901112233'), [])

    def test_global_search_people_carries_the_same_fields(self):
        r = self.api(self.student).get('/api/v1/search/', {'q': '@c_t', 'type': 'people'}).json()
        row = next(x for x in r['results'] if x['id'] == str(self.teacher.id))
        self.assertEqual((row['role'], row['can_message'], row['direct_status']), ('teacher', 'request', None))


class SpamReportTests(BaseChatRules):
    def setUp(self):
        super().setUp()
        self.room = ChatRoom.objects.create(
            kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.student, direct_status=ChatRoom.DirectStatus.ACTIVE,
        )
        Message.objects.create(room=self.room, sender=self.student, text='reklama reklama')

    def report(self, user, **body):
        body = {'reason': 'advertising', 'comment': 'reklama yuboryapti', **body}
        return self.api(user).post(f'/api/v1/chat/rooms/{self.room.id}/report/', body, format='json')

    def test_any_side_can_report_and_chat_is_blocked_at_once(self):
        r = self.report(self.teacher)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.data['reporter']['username'], r.data['reported']['username']), ('c_t', 'c_s'))
        self.room.refresh_from_db()
        self.assertEqual(self.room.direct_status, 'spam')
        # belgilangan odam yoza olmaydi, qayta so'rov ham yubora olmaydi
        sent = self.api(self.student).post(f'/api/v1/chat/rooms/{self.room.id}/messages/', {'text': 'hoy'}, format='json')
        self.assertEqual(sent.status_code, 403)
        again = self.api(self.student).post('/api/v1/chat/rooms/direct/request/', {'teacher': str(self.teacher.id)}, format='json')
        self.assertEqual(again.status_code, 403)
        # o'qituvchi ham accept/open orqali ocha olmaydi
        self.assertEqual(self.api(self.teacher).post(
            '/api/v1/chat/rooms/direct/respond/', {'room_id': str(self.room.id), 'action': 'accept'}, format='json').status_code, 403)
        self.assertEqual(self.api(self.teacher).post(
            '/api/v1/chat/rooms/direct/open/', {'user_id': str(self.student.id)}, format='json').status_code, 403)

    def test_student_and_parent_can_report_too(self):
        self.assertEqual(self.report(self.student, reason='insult').status_code, 201)
        parent_room = ChatRoom.objects.get(kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=self.parent)
        r = self.api(self.parent).post(f'/api/v1/chat/rooms/{parent_room.id}/report/', {'reason': 'other'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)

    def test_validation_and_access(self):
        self.assertEqual(self.report(self.teacher, reason='zzz').status_code, 400)
        self.assertEqual(self.report(self.classmate).status_code, 403)  # xona a'zosi emas
        group = self.api(self.teacher).post(f'/api/v1/chat/rooms/{self.course.chat_room.id}/report/', {'reason': 'other'}, format='json')
        self.assertEqual(group.status_code, 400)  # guruhni emas, faqat shaxsiy suhbatni

    def test_double_report_is_idempotent_and_admins_are_notified(self):
        with self.captureOnCommitCallbacks(execute=True):
            first = self.report(self.teacher).data['id']
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.report(self.teacher).data['id'], first)
        self.assertEqual(SpamReport.objects.count(), 1)
        self.assertEqual(NotificationRecipient.objects.filter(user=self.admin, notification__kind='spam_report').count(), 1)

    def test_admin_list_resolve_dismiss_unblock(self):
        rid = self.report(self.teacher).data['id']
        self.assertEqual(self.api(self.teacher).get('/api/v1/admin/reports/').status_code, 403)
        listing = self.api(self.admin).get('/api/v1/admin/reports/', {'status': 'open'}).json()
        self.assertEqual([x['id'] for x in listing['results']], [rid])
        detail = self.api(self.admin).get(f'/api/v1/admin/reports/{rid}/').json()
        self.assertEqual(detail['recent_messages'][0]['text'], 'reklama reklama')
        # tasdiqlash: chat bloklangan qoladi
        self.assertEqual(self.api(self.admin).post(f'/api/v1/admin/reports/{rid}/resolve/').json()['status'], 'resolved')
        self.room.refresh_from_db()
        self.assertEqual(self.room.direct_status, 'spam')
        # admin chatni qayta ochadi
        unblocked = self.api(self.admin).post(f'/api/v1/admin/reports/{rid}/unblock/').json()
        self.assertEqual(unblocked['room_status'], 'active')
        self.room.refresh_from_db()
        self.assertEqual(self.room.direct_status, 'active')
        sent = self.api(self.student).post(f'/api/v1/chat/rooms/{self.room.id}/messages/', {'text': 'kechiring'}, format='json')
        self.assertEqual(sent.status_code, 201)

    def test_dismiss_restores_the_previous_status(self):
        ChatRoom.objects.filter(pk=self.room.pk).update(direct_status=ChatRoom.DirectStatus.PENDING)
        rid = self.report(self.student).data['id']
        body = self.api(self.admin).post(f'/api/v1/admin/reports/{rid}/dismiss/').json()
        self.assertEqual((body['status'], body['room_status']), ('dismissed', 'pending'))


class RoleLabelTests(BaseChatRules):
    def test_role_is_present_on_sender_last_message_members_and_other_user(self):
        room = self.course.chat_room
        services.send_message(user=self.student, room_id=room.id, text='Salom')
        rooms = self.api(self.teacher).get('/api/v1/chat/rooms/').json()['results']
        self.assertEqual(rooms[0]['last_message']['sender_role'], 'student')
        messages = self.api(self.teacher).get(f'/api/v1/chat/rooms/{room.id}/messages/').json()
        rows = messages['results'] if isinstance(messages, dict) else messages
        self.assertEqual(rows[-1]['sender']['role'], 'student')
        members = self.api(self.teacher).get(f'/api/v1/chat/rooms/{room.id}/members/').json()
        self.assertEqual({m['role'] for m in members}, {'teacher', 'student'})
        direct = self.api(self.teacher).post('/api/v1/chat/rooms/direct/open/', {'user_id': str(self.parent.id)}, format='json').json()
        self.assertEqual(direct['other_user']['role'], 'parent')
