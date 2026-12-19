"""Uchala rol (o'qituvchi, o'quvchi, kuzatuvchi) uchun to'liq namunaviy ma'lumot.

    python manage.py seed_fake                    # teacher / student / perents; yangi ochilgan hisoblarga parol: 1
    python manage.py seed_fake --teacher Kamron --student ali --parent vali    # shu (mavjud) hisoblarni to'ldiradi
    python manage.py seed_fake --clear            # faqat namunaviy ma'lumotni o'chiradi

Nima yaratiladi: 2 guruh va 1 klub, 6 haftalik o'tgan darslar (davomat, diqqat, baho) va 2 haftalik kelgusi darslar, uy
vazifalari (baholangan / tekshiruvda / topshirilmagan), testlar va urinishlar, oylik to'lovlar, guruh va shaxsiy chat, kanal,
bildirishnomalar, 5 ta qo'shimcha o'quvchi (`fake_...`).

Xavfsizlik:
  - mavjud hisob HECH QACHON o'chirilmaydi, paroli va profili o'zgarmaydi; hisob boshqa rolda bo'lsa to'xtaydi;
  - namunaviy qatorlarning id'si o'qituvchi + kalitdan hisoblanadi (`_uid`), shuning uchun qayta ishga tushirish va
    `--clear` faqat o'zi yaratganini o'chiradi — haqiqiy kurs, xabar va hisoblarga tegmaydi;
  - yozuvlar to'g'ridan-to'g'ri bazaga qo'yiladi: push, SMS, email yuborilmaydi; hammasi bitta tranzaksiyada.
"""
import random
import uuid
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Consent, ParentChildLink, User
from apps.chat import channel_service
from apps.chat import services as chat_services
from apps.chat.models import ChatRoom, Message, RoomRead
from apps.homework import questions as hw_questions
from apps.homework import rules
from apps.homework.models import Assignment, AssignmentQuestion, Submission, SubmissionAnswer
from apps.homework.services import five_from_percent
from apps.lessons.models import (
    Attendance, AttentionCheck, Course, CoursePayment, Enrollment, FocusEvent, Lesson, LessonRating,
)
from apps.notifications.models import Notification, NotificationRecipient
from apps.quizzes import services as quiz_services
from apps.quizzes.models import Option, Question, Quiz, QuizAttempt

PASSWORD = '1'
NAMESPACE = uuid.UUID('5f1d8a52-0c57-4f0e-9d0a-7a0f3c1e9b11')
PAST_WEEKS, NEXT_WEEKS = 6, 2
# username, ism, familiya, daraja (0-1: davomat, ball va diqqat shundan kelib chiqadi)
EXTRA = [
    ('fake_nilufar', 'Nilufar', 'Rahimova', 0.95), ('fake_dilnoza', 'Dilnoza', 'Karimova', 0.85),
    ('fake_madina', 'Madina', 'Tosheva', 0.75), ('fake_bobur', 'Bobur', 'Saidov', 0.6), ('fake_jasur', 'Jasur', 'Bekov', 0.4),
]
MAIN_LEVEL = 0.85
GROUPS = [  # kalit, nomi, fan, tavsif, hafta kunlari (0 = dushanba), soat, oylik to'lov, mavzular
    ('math', 'Algebra · 7-sinf', Course.Subject.MATH, 'Kvadrat tenglamalar, funksiyalar va grafiklar', (0, 2, 4), 15, 400_000,
     ['Kvadrat tenglamalar', 'Diskriminant', 'Viyet teoremasi', 'Funksiya grafigi', 'Parabola', 'Tengsizliklar', 'Takrorlash']),
    ('english', "Ingliz tili · Boshlang'ich", Course.Subject.ENGLISH, "Grammatika va so'zlashuv asoslari", (1, 3), 17, 350_000,
     ['Present Simple', 'Present Continuous', 'Past Simple', 'Articles', 'Daily routine', 'Travel', 'Revision']),
]
QUIZZES = {  # savol, variantlar, to'g'ri variant tartibi
    'math': ('Kvadrat tenglamalar testi', [
        ('x² − 5x + 6 = 0 tenglamaning ildizlari', ['2 va 3', '1 va 6', '−2 va −3', '5 va 6'], 0),
        ("D < 0 bo'lsa, haqiqiy ildizlar soni", ['2 ta', '1 ta', "yo'q", 'cheksiz'], 2),
        ('x² = 49 tenglamaning ildizlari', ['7', '±7', '−7', '49'], 1),
        ('y = x² grafigi nima?', ["to'g'ri chiziq", 'giperbola', 'aylana', 'parabola'], 3),
        ('x² − 6x + 9 = 0 nechta turli ildizga ega?', ['1', '2', '0', '3'], 0),
    ]),
    'english': ('Present Simple test', [
        ('She ___ to school every day.', ['go', 'goes', 'going', 'gone'], 1),
        ('___ you like tea?', ['Does', 'Is', 'Do', 'Are'], 2),
        ('They ___ TV now.', ['are watching', 'watch', 'watches', 'watched'], 0),
        ('I ___ born in 2010.', ['am', 'were', 'is', 'was'], 3),
        ('It is ___ apple.', ['a', 'an', 'the', '—'], 1),
    ]),
}


class Command(BaseCommand):
    help = "O'qituvchi, o'quvchi va kuzatuvchi uchun namunaviy ma'lumot (mavjud hisoblarga zarar yetkazmaydi)."

    def add_arguments(self, parser):
        parser.add_argument('--teacher', default='teacher')
        parser.add_argument('--student', default='student')
        parser.add_argument('--parent', default='perents')
        parser.add_argument('--clear', action='store_true', help="Faqat namunaviy ma'lumotni o'chirish")

    @transaction.atomic
    def handle(self, *args, **options):
        self.now = timezone.now()
        self.rng = random.Random(2026)
        if options['clear']:
            self.teacher = self._find(options['teacher'], User.Role.TEACHER)
            if self.teacher is None:
                raise CommandError(f"O'qituvchi topilmadi: {options['teacher']}")
            self._clear(with_accounts=True)
            self.stdout.write(self.style.SUCCESS("Namunaviy ma'lumot o'chirildi. Asosiy hisoblar joyida."))
            return

        self.created = []
        self.teacher = self._account(options['teacher'], User.Role.TEACHER, 'Malika', 'Karimova')
        self.student = self._account(options['student'], User.Role.STUDENT, 'Sardor', 'Aliyev')
        self.parent = self._account(options['parent'], User.Role.PARENT, 'Aziz', 'Aliyev')
        if not self.teacher.is_approved:
            raise CommandError(f"{self.teacher.username} hali tasdiqlanmagan o'qituvchi — avval admin tasdiqlasin.")
        self._clear(with_accounts=False)

        extras = {
            self._account(username, User.Role.STUDENT, first, last, pk=uuid.uuid5(NAMESPACE, username)): level
            for username, first, last, level in EXTRA
        }
        self.levels = {self.student: MAIN_LEVEL, **extras}
        self.students = list(self.levels)
        self._family()
        self.courses = {}
        for spec in GROUPS:
            self._group(*spec)
        self._club()
        self._direct_chats_and_channel()
        self._notifications()
        self._report()

    # ── yordamchilar ──
    def _uid(self, key) -> uuid.UUID:
        return uuid.uuid5(NAMESPACE, f'{self.teacher.pk}:{key}')

    @staticmethod
    def _at(obj, when) -> None:
        """`created_at` avtomatik "hozir" bo'ladi — o'tgan sana bilan almashtiriladi."""
        type(obj)._base_manager.filter(pk=obj.pk).update(created_at=when, updated_at=when)

    @staticmethod
    def _find(username, role):
        user = User.objects.filter(username=username).first() or User.objects.filter(username__iexact=username).first()
        if user is not None and user.role != role:
            raise CommandError(
                f"{user.username} — {user.get_role_display()}, kerakli rol: {User.Role(role).label}. Hech narsa o'zgarmadi.")
        return user

    def _account(self, username, role, first_name, last_name, pk=None) -> User:
        user = self._find(username, role)
        if user is None:
            user = User(username=username, role=role, first_name=first_name, last_name=last_name, email_exempt=True)
            if pk:
                user.pk = pk
            user.set_password(PASSWORD)  # to'g'ridan-to'g'ri — parol validatsiyasi API'da
            user.save()
            self.created.append(user.username)
        return user

    def _clear(self, with_accounts: bool) -> None:
        """Faqat shu buyruq yaratgan qatorlar (id bo'yicha). Guruh o'chsa dars, davomat, to'lov va chati ham ketadi."""
        Notification.objects.filter(pk__in=[self._uid(f'note:{i}') for i in range(50)]).delete()
        Message.objects.filter(pk__in=[self._uid(f'dm:{who}:{i}') for who in ('student', 'parent') for i in range(50)]).delete()
        ChatRoom.objects.filter(pk=self._uid('channel')).delete()
        course_ids = [self._uid(f'course:{key}') for key in [g[0] for g in GROUPS] + ['club']]
        Assignment.objects.filter(course_id__in=course_ids).delete()
        Quiz.objects.filter(course_id__in=course_ids).delete()
        Course.all_objects.filter(pk__in=course_ids).delete()
        # shaxsiy chat faqat o'zimiz ochgan va haqiqiy xabar yozilmagan bo'lsa o'chadi
        ChatRoom.objects.filter(pk__in=[self._uid('direct:student'), self._uid('direct:parent')], messages__isnull=True).delete()
        if with_accounts:
            link = ParentChildLink.objects.filter(pk=self._uid('link')).first()
            if link is not None:
                Consent.objects.filter(pk__in=[self._uid(f'consent:{k}') for k in Consent.Kind.values]).delete()
                link.delete()
            # qo'shimcha o'quvchilar boshqa o'qituvchining namunasida ham qatnashayotgan bo'lishi mumkin
            User.objects.filter(pk__in=[uuid.uuid5(NAMESPACE, row[0]) for row in EXTRA], enrollments__isnull=True).delete()

    # ── oila ──
    def _family(self) -> None:
        # shaxsiy chatlar bog'lanish va guruhga yozishdan OLDIN: aks holda signal ularni tasodifiy id bilan ochadi va --clear topa olmaydi
        for who, person in (('student', self.student), ('parent', self.parent)):
            ChatRoom.objects.get_or_create(
                kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=person,
                defaults={'id': self._uid(f'direct:{who}'), 'direct_status': ChatRoom.DirectStatus.ACTIVE},
            )
        link, created = ParentChildLink.objects.get_or_create(
            parent=self.parent, student=self.student,
            defaults={'id': self._uid('link'), 'status': ParentChildLink.Status.APPROVED, 'responded_at': self.now},
        )
        if link.status != ParentChildLink.Status.APPROVED:
            raise CommandError(
                f"{self.parent.username} va {self.student.username} bog'lanishi tasdiqlanmagan ({link.get_status_display()}). "
                "Uni o'quvchining o'zi tasdiqlashi kerak. Hech narsa o'zgarmadi.")
        if created:
            for kind in Consent.Kind.values:
                Consent.objects.get_or_create(
                    student=self.student, kind=kind,
                    defaults={'id': self._uid(f'consent:{kind}'), 'granted_by': self.parent, 'granted': True},
                )

    # ── guruh ──
    def _course(self, key, title, subject, description, members, **extra) -> Course:
        since = self.now - timedelta(weeks=PAST_WEEKS + 1)
        course = Course.objects.create(
            id=self._uid(f'course:{key}'), teacher=self.teacher, title=title, subject=subject, description=description,
            is_listed=False, **extra,
        )
        self._at(course, since)
        self._at(chat_services.ensure_course_room(course), since)
        for student in members:
            Enrollment.objects.create(course=course, student=student, status=Enrollment.Status.APPROVED, joined_at=since)
        self.courses[key] = course
        return course

    def _group(self, key, title, subject, description, weekdays, hour, fee, topics) -> None:
        members = self.students if key == 'math' else self.students[:4]
        course = self._course(
            key, title, subject, description, members, lessons_per_week=len(weekdays), monthly_fee=fee, payment_day=10,
            payment_reminder_days=[3],
        )
        done = self._lessons(course, members, weekdays, hour, topics)
        self._homework(course, members, done)
        self._quiz(key, course, members)
        self._payments(course, members)
        self._chat(course.chat_room, [
            (self.teacher, 'Assalomu alaykum! Ertangi darsga daftar va ruchkangizni tayyorlab keling 📚', 50),
            (self.student, "Vaalaykum assalom, xo'p bo'ladi ustoz!", 49),
            (members[1], 'Uy vazifasini qachongacha topshiramiz?', 30),
            (self.teacher, "Muddati vazifaning o'zida yozilgan, kechikmang 🙂", 29),
            (members[2], 'Rahmat, tushunarli!', 28),
            (self.teacher, 'Bugungi darsda hamma faol qatnashdi, barakalla! 👏', 4),
        ])

    def _lessons(self, course, members, weekdays, hour, topics) -> list:
        today, done, index = timezone.localdate(), [], 0
        for offset in range(-7 * PAST_WEEKS, 7 * NEXT_WEEKS + 1):
            day = today + timedelta(days=offset)
            if day.weekday() not in weekdays:
                continue
            starts = timezone.make_aware(datetime.combine(day, time(hour)))
            ends = starts + timedelta(minutes=60)
            if starts <= self.now <= ends:
                continue  # hozir ketayotgan bo'lishi kerak bo'lgan dars: LiveKit xonasi yo'q, yaratilmaydi
            past = ends < self.now
            lesson = Lesson.objects.create(
                course=course, title=topics[index % len(topics)], starts_at=starts, duration_min=60,
                status=Lesson.Status.FINISHED if past else Lesson.Status.SCHEDULED,
                live_started_at=starts if past else None, first_live_at=starts if past else None,
            )
            index += 1
            if past:
                done.append(lesson)
                for student in members:
                    self._attendance(lesson, student, starts, ends)
        return done

    def _attendance(self, lesson, student, starts, ends) -> None:
        level, rng = self.levels[student], self.rng
        if rng.random() > 0.6 + level * 0.4:
            return  # kelmagan
        late = rng.random() > 0.5 + level * 0.5
        joined = starts + timedelta(minutes=rng.randint(12, 20) if late else rng.randint(0, 4))
        Attendance.objects.create(
            lesson=lesson, student=student, joined_at=joined, left_at=ends - timedelta(minutes=rng.randint(0, 3)),
            late_reason='Internet sekin ishladi' if late else '',
            teacher_note='Darsda faol qatnashdi' if level > 0.8 and rng.random() > 0.6 else '',
        )
        for step in (22, 34, 46):
            due = starts + timedelta(minutes=step)
            AttentionCheck.objects.create(
                lesson=lesson, student=student, due_at=due,
                answered_at=due + timedelta(seconds=rng.randint(2, 12)) if rng.random() < level else None,
            )
        if rng.random() > level:  # dars oynasidan chiqib-kirgan
            left = starts + timedelta(minutes=rng.randint(22, 50))
            back = left + timedelta(seconds=rng.randint(10, 90))
            for kind, when in ((FocusEvent.Kind.EXIT, left), (FocusEvent.Kind.RETURN, back)):
                self._at(FocusEvent.objects.create(lesson=lesson, student=student, kind=kind), when)
        if rng.random() > 0.5:
            self._at(LessonRating.objects.create(
                lesson=lesson, student=student, stars=rng.choice([4, 5, 5]),
                description=rng.choice(['', "Zo'r dars bo'ldi", 'Tushunarli']),
            ), ends + timedelta(minutes=10))

    # ── uy vazifasi ──
    def _homework(self, course, members, lessons) -> None:
        now = self.now
        for lesson in lessons[-5:-2]:  # muddati o'tgan, baholangan
            given = lesson.starts_at + timedelta(hours=2)
            task = self._assignment(course, lesson, f'{lesson.title}: mashqlar', given, given + timedelta(days=2))
            for student in members:
                if self.rng.random() <= 0.5 + self.levels[student] * 0.5:  # qolganlari topshirmagan
                    self._submission(task, student, given + timedelta(hours=self.rng.randint(5, 30)), reviewed=True)
        # o'qituvchi tekshirishini kutayotgan ishlar va hali hech kim topshirmagan vazifa
        waiting = self._assignment(course, None, 'Mustaqil ish', now - timedelta(days=1), now + timedelta(days=1))
        for student in members[:3]:
            self._submission(waiting, student, now - timedelta(hours=self.rng.randint(2, 20)), reviewed=False)
        self._assignment(course, None, 'Keyingi darsga tayyorgarlik', now - timedelta(hours=3), now + timedelta(days=3))

    def _assignment(self, course, lesson, title, given, due) -> Assignment:
        task = Assignment.objects.create(
            course=course, author=self.teacher, lesson=lesson, title=title, due_at=due, published_at=given,
            description="Savollarga javob bering, yechimni to'liq yozing.", ai_check=False, announce_in_chat=False,
        )
        self._at(task, given)
        AssignmentQuestion.objects.create(
            assignment=task, order=0, type=AssignmentQuestion.Type.SINGLE, text="Mavzu bo'yicha to'g'ri tasdiqni tanlang.",
            options=['Qoida har doim ishlaydi', 'Qoidaning istisnolari bor', "Qoida yo'q"], correct=[1], points=2,
        )
        AssignmentQuestion.objects.create(
            assignment=task, order=1, type=AssignmentQuestion.Type.LONG, points=3,
            text="O'z so'zingiz bilan tushuntiring va misol keltiring.",
        )
        return task

    def _submission(self, task, student, when, reviewed) -> None:
        level = self.levels[student]
        submission = Submission.objects.create(assignment=task, student=student, file='', status=Submission.Status.PENDING_REVIEW)
        single, essay = task.questions.order_by('order')
        correct = self.rng.random() < level
        SubmissionAnswer.objects.create(
            submission=submission, question=single, answer=[1] if correct else [0],
            auto_score=2 if correct else 0, final_score=2 if correct else 0,
        )
        SubmissionAnswer.objects.create(
            submission=submission, question=essay, final_score=max(1, round(level * 3)) if reviewed else None,
            answer="Men buni shunday tushundim: avval qoidani qo'llaymiz, keyin natijani tekshiramiz.",
        )
        if reviewed:
            percent = hw_questions.percent(submission)
            submission.status = Submission.Status.DONE
            submission.overall_score, submission.grade = percent, rules.grade_label(percent)
            submission.grade_value = five_from_percent(percent)
            submission.teacher_comment = 'Barakalla, davom eting!' if percent >= 70 else 'Mavzuni yana bir bor takrorlang.'
            submission.reviewed_by, submission.reviewed_at = self.teacher, min(when + timedelta(hours=10), self.now)
            submission.checked_at = submission.reviewed_at
            submission.save()
        self._at(submission, when)

    # ── test ──
    def _quiz(self, key, course, members) -> None:
        title, rows = QUIZZES[key]
        for suffix, days_ago, takers in (('', 9, members), (' (takror)', 1, [])):  # topshirilgan va hali ochiq
            quiz = Quiz.objects.create(
                course=course, author=self.teacher, subject=course.subject, topic=title, title=f'{title}{suffix}', max_attempts=2,
            )
            questions = []
            for order, (text, options, right) in enumerate(rows):
                question = Question.objects.create(quiz=quiz, text=text, order=order, points=2)
                questions.append((question, right, [
                    Option.objects.create(question=question, text=option, is_correct=i == right, order=i)
                    for i, option in enumerate(options)
                ]))
            given = self.now - timedelta(days=days_ago)
            for student in takers:
                answers = []
                for question, right, options in questions:
                    pick = right if self.rng.random() < self.levels[student] else (right + 1) % len(options)
                    answers.append({'question': question, 'selected_option': options[pick]})
                attempt = quiz_services.submit_attempt(
                    student=student, quiz=quiz, answers=answers, duration_seconds=self.rng.randint(120, 600),
                )
                self._at(attempt, given + timedelta(hours=self.rng.randint(1, 40)))
            self._at(quiz, given)
            Quiz.objects.filter(pk=quiz.pk).update(due_at=given + timedelta(days=4))

    # ── to'lov ──
    def _payments(self, course, members) -> None:
        this_month = timezone.localdate().replace(day=1)
        last_month = (this_month - timedelta(days=1)).replace(day=1)
        for student in members:
            for period in (last_month, this_month):
                if period == this_month and self.levels[student] < 0.8:
                    continue  # joriy oy uchun hali to'lamaganlar
                paid = min(timezone.make_aware(datetime.combine(period + timedelta(days=4), time(12))), self.now)
                CoursePayment.objects.create(
                    course=course, student=student, period=period, amount=course.monthly_fee, paid_at=paid, recorded_by=self.teacher,
                )

    # ── klub, chat, kanal ──
    def _club(self) -> None:
        members = self.students[:4]
        course = self._course(
            'club', 'Speaking Club', Course.Subject.ENGLISH, 'Erkin suhbat klubi', members, kind=Course.Kind.CLUB)
        self._lessons(course, members, (5,), 11, ['Movies', 'Food', 'Hobbies', 'Cities'])
        self._chat(course.chat_room, [
            (self.teacher, 'Hello everyone! Shanba kungi mavzu: Hobbies 🎬', 26), (self.student, 'Great, see you!', 25),
        ])

    def _chat(self, room, rows, key=None) -> None:
        """`rows`: (kim, matn, necha soat oldin). O'qituvchi hammasini o'qigan, boshqalarda oxirgi xabar o'qilmagan."""
        for index, (sender, text, hours) in enumerate(rows):
            extra = {'id': self._uid(f'{key}:{index}')} if key else {}
            self._at(Message.objects.create(room=room, sender=sender, text=text, **extra), self.now - timedelta(hours=hours))
        last = self.now - timedelta(hours=rows[-1][2])
        for user in {row[0] for row in rows}:
            RoomRead.objects.get_or_create(
                room=room, user=user, defaults={'last_read_at': self.now if user == self.teacher else last - timedelta(minutes=1)})
        ChatRoom.objects.filter(pk=room.pk).update(updated_at=last)

    def _direct_chats_and_channel(self) -> None:
        def direct(person):
            return ChatRoom.objects.get(kind=ChatRoom.Kind.DIRECT, teacher=self.teacher, student=person)

        self._chat(direct(self.student), [
            (self.student, 'Ustoz, uy vazifasining 3-misolini tushunmadim.', 22),
            (self.teacher, "Ertaga darsdan keyin 10 daqiqa qolsangiz, birga ko'ramiz.", 21),
            (self.student, "Xo'p, rahmat!", 20),
        ], key='dm:student')
        self._chat(direct(self.parent), [
            (self.parent, "Assalomu alaykum! Farzandimning o'qishi qanday ketyapti?", 46),
            (self.teacher, 'Vaalaykum assalom! Yaxshi, darslarda faol. Faqat uy vazifasini vaqtida topshirsin.', 45),
            (self.parent, "Rahmat, o'zim nazorat qilaman.", 44),
        ], key='dm:parent')

        channel = ChatRoom.objects.create(
            id=self._uid('channel'), kind=ChatRoom.Kind.CHANNEL, teacher=self.teacher, title="E'lonlar va foydali materiallar",
            description="O'quvchilar va ota-onalar uchun",
        )
        channel_service.add_members(
            teacher=self.teacher, room_id=channel.pk, course_ids=[str(self.courses[g[0]].pk) for g in GROUPS])
        self._chat(channel, [
            (self.teacher, "Kanalimizga xush kelibsiz! Bu yerda e'lonlar va foydali materiallar bo'ladi.", 100),
            (self.teacher, "Ota-onalar diqqatiga: keyingi hafta ochiq dars o'tkazamiz.", 10),
        ])

    # ── bildirishnomalar ──
    def _notifications(self) -> None:
        rows = [  # kimga, matn, tur, necha soat oldin, o'qilganmi
            (self.student, 'Yangi uy vazifasi: «Keyingi darsga tayyorgarlik»', 'new_assignment', 3, False),
            (self.student, 'Yangi test: «Kvadrat tenglamalar testi (takror)»', 'new_quiz', 24, False),
            (self.student, 'Uy vazifangiz baholandi', 'homework_reviewed', 30, True),
            (self.parent, "Farzandingiz darsga o'z vaqtida qo'shildi", 'attendance.joined', 26, True),
            (self.parent, 'Farzandingizning uy vazifasi baholandi', 'homework_reviewed', 30, False),
            (self.teacher, "O'quvchi uy vazifasini topshirdi: «Mustaqil ish»", 'homework_submitted', 5, False),
            (self.teacher, 'Bugungi darslaringizni tekshirib chiqing', 'lesson_reminder', 8, True),
        ]
        for index, (user, text, kind, hours, read) in enumerate(rows):
            when = self.now - timedelta(hours=hours)
            note = Notification.objects.create(
                id=self._uid(f'note:{index}'), sender=self.teacher, description=text, target_type=Notification.Target.USER, kind=kind,
            )
            self._at(note, when)
            self._at(NotificationRecipient.objects.create(
                notification=note, user=user, read_at=when + timedelta(hours=1) if read else None,
            ), when)

    def _report(self) -> None:
        ids = [c.pk for c in self.courses.values()]
        lessons = Lesson.objects.filter(course_id__in=ids)
        clear = 'python manage.py seed_fake --clear'
        if self.teacher.username != 'teacher':
            clear += f' --teacher {self.teacher.username}'
        self.stdout.write(self.style.SUCCESS('\n'.join([
            "Namunaviy ma'lumot tayyor:",
            f"  O'qituvchi:  {self.teacher.username}",
            f"  O'quvchi:    {self.student.username}",
            f'  Kuzatuvchi:  {self.parent.username}',
            f"  Yangi ochilgan hisoblar (parol: {PASSWORD}): {', '.join(self.created) or '-'}",
            f"  Darslar: {lessons.filter(status='finished').count()} o'tgan, {lessons.filter(status='scheduled').count()} kelgusi"
            f' · Davomat: {Attendance.objects.filter(lesson__in=lessons).count()}',
            f'  Vazifalar: {Assignment.objects.filter(course_id__in=ids).count()}'
            f' · Topshiriqlar: {Submission.objects.filter(assignment__course_id__in=ids).count()}'
            f' · Testlar: {Quiz.objects.filter(course_id__in=ids).count()}'
            f' · Urinishlar: {QuizAttempt.objects.filter(quiz__course_id__in=ids).count()}'
            f" · To'lovlar: {CoursePayment.objects.filter(course_id__in=ids).count()}",
            f"O'chirish: {clear}",
        ])))
