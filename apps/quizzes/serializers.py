import math
import random
import re

from django.db.models import Prefetch, prefetch_related_objects
from django.db.models.manager import BaseManager
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.accounts.models import User
from apps.core.limits import MAX_NOTE, check_ahead
from apps.lessons.models import Course

from . import grading
from .models import AiQuizJob, AnswerResponse, Option, Question, QuestionGroup, QuestionImage, Quiz, QuizAttempt

T = Question.Type
_BLANK_RE = re.compile(r'\{\{(\d{1,4})\}\}')

# ─── Yaratish (o'qituvchi yozadi) ──────────────────────────────────────────


class OptionWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Option
        fields = ['text', 'is_correct', 'order']


class PairWriteSerializer(serializers.Serializer):
    left = serializers.CharField(max_length=500)
    right = serializers.CharField(max_length=500)


class BlankWriteSerializer(serializers.Serializer):
    answers = serializers.ListField(
        child=serializers.CharField(max_length=500), allow_empty=False,
    )


class OwnedQuestionImageField(serializers.PrimaryKeyRelatedField):
    """Savolga faqat O'ZI yuklagan rasmni biriktirish mumkin (admin — istalganini)."""

    def get_queryset(self):
        user = getattr(self.context.get('request'), 'user', None)
        if user is None or not user.is_authenticated:
            return QuestionImage.objects.none()
        if user.role in (User.Role.ADMIN, User.Role.SUPER_ADMIN) or user.is_superuser:
            return QuestionImage.objects.all()
        return QuestionImage.objects.filter(owner=user)


def _question_image_url(question, context) -> str | None:
    if not question.image_id:
        return None
    url = question.image.file.url
    request = context.get('request')
    return request.build_absolute_uri(url) if request else url


class StrictNested:
    """Test `PATCH` qilinganda (`partial=True`) ichki savol va guruhlar ham "qisman" bo'lib qoladi: standart qiymatlar qo'yilmaydi,
    majburiy maydonlar tekshirilmaydi. Savollar esa to'liq almashtiriladi, shuning uchun har biri alohida, to'liq tekshiriladi."""

    def run_validation(self, data=serializers.empty):
        if self.parent is not None and getattr(self.root, 'partial', False):
            return type(self)(context=self.context).run_validation(data)
        return super().run_validation(data)


class GroupWriteSerializer(StrictNested, serializers.Serializer):
    """Savollar guruhi (umumiy matn parchasi/audio). `id` berilsa — mavjud guruh
    saqlanadi (yuklangan audio yo'qolmasligi uchun), berilmasa yangi yaratiladi."""

    id = serializers.UUIDField(required=False)
    title = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')
    passage = serializers.CharField(max_length=30000, required=False, allow_blank=True, default='')
    # Berilmasa mavjud skript saqlanadi (frontend uni qayta yubormaydi)
    transcript = serializers.CharField(max_length=30000, required=False, allow_blank=True)


class QuestionWriteSerializer(StrictNested, serializers.Serializer):
    """Savol turiga qarab maydonlar `validate()`da tekshiriladi (frontend kontrakti:
    BACKEND_QUIZ_TYPES.md). `type` kelmasa — `single` (eski format)."""

    type = serializers.ChoiceField(choices=Question.Type.choices, default=T.SINGLE)
    text = serializers.CharField()
    points = serializers.IntegerField(min_value=1, max_value=100, default=2)
    order = serializers.IntegerField(min_value=0, max_value=10_000, required=False)
    # Shu so'rovdagi `groups` ro'yxatidagi guruhning tartib raqami (0 dan)
    group = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    options = OptionWriteSerializer(many=True, required=False)
    correct_bool = serializers.BooleanField(required=False)
    accepted_answers = serializers.ListField(
        child=serializers.CharField(max_length=500), required=False,
    )
    tolerance = serializers.FloatField(min_value=0, default=0)
    case_sensitive = serializers.BooleanField(default=False)
    pairs = PairWriteSerializer(many=True, required=False)
    items = serializers.ListField(child=serializers.CharField(max_length=500), required=False)
    blanks = BlankWriteSerializer(many=True, required=False)
    min_words = serializers.IntegerField(min_value=0, max_value=2000, required=False, default=0)  # essay
    # Savol rasmi (`POST /quizzes/question-images/` qaytargan id) va rasmdan keyingi matn
    image = OwnedQuestionImageField(required=False, allow_null=True)
    text_after = serializers.CharField(required=False, allow_blank=True, default='')

    def validate(self, attrs):
        getattr(self, f'_check_{attrs["type"]}')(attrs)
        return attrs

    @staticmethod
    def _fail(field, message):
        raise serializers.ValidationError({field: message})

    @property
    def _draft(self) -> bool:
        # Qoralama (draft) testda to'g'ri javob hali belgilanmagan bo'lishi
        # mumkin — e'lon qilishda (`services.publish_quiz`) tekshiriladi.
        return bool(self.context.get('draft'))

    def _check_single(self, attrs):
        options = attrs.get('options') or []
        if len(options) < 2:
            self._fail('options', _("Har bir savolda kamida 2 ta variant bo'lishi kerak."))
        correct = sum(1 for o in options if o.get('is_correct'))
        if correct > 1 or (correct != 1 and not self._draft):
            self._fail('options', _("Har bir savolda aynan 1 ta to'g'ri variant belgilanishi kerak."))

    def _check_multiple(self, attrs):
        options = attrs.get('options') or []
        if len(options) < 2:
            self._fail('options', _("Har bir savolda kamida 2 ta variant bo'lishi kerak."))
        if not self._draft and not any(o.get('is_correct') for o in options):
            self._fail('options', _("Kamida 1 ta to'g'ri variant belgilanishi kerak."))

    def _check_true_false(self, attrs):
        if 'correct_bool' not in attrs:
            self._fail('correct_bool', _("To'g'ri javob (correct_bool) majburiy."))

    def _check_numeric(self, attrs):
        answers = attrs.get('accepted_answers') or []
        if not answers:
            self._fail('accepted_answers', _('Kamida 1 ta qabul qilinadigan javob kerak.'))
        if any(grading.parse_number(a) is None for a in answers):
            self._fail('accepted_answers', _("Javoblar son ko'rinishida bo'lishi kerak (masalan 3.14)."))
        if not math.isfinite(attrs['tolerance']):
            self._fail('tolerance', _("Tolerantlik chekli son bo'lishi kerak."))

    def _check_essay(self, attrs):
        pass  # to'g'ri javob yo'q: insho o'qituvchi (yoki AI) tomonidan baholanadi

    def _check_text(self, attrs):
        answers = attrs.get('accepted_answers') or []
        if not answers or any(not a.strip() for a in answers):
            self._fail('accepted_answers', _("Kamida 1 ta bo'sh bo'lmagan javob kerak."))

    def _check_matching(self, attrs):
        pairs = attrs.get('pairs') or []
        if len(pairs) < 2:
            self._fail('pairs', _('Kamida 2 ta juft kerak.'))
        lefts = [grading.normalize_text(p['left']) for p in pairs]
        rights = [grading.normalize_text(p['right']) for p in pairs]
        if '' in lefts or '' in rights:
            self._fail('pairs', _("Juft qiymatlari bo'sh bo'lmasligi kerak."))
        if len(set(lefts)) != len(lefts) or len(set(rights)) != len(rights):
            self._fail('pairs', _('Chap va o\'ng qiymatlar takrorlanmasligi kerak.'))

    def _check_ordering(self, attrs):
        items = attrs.get('items') or []
        if len(items) < 2 or any(not i.strip() for i in items):
            self._fail('items', _("Kamida 2 ta bo'sh bo'lmagan element kerak."))

    def _check_fill_blank(self, attrs):
        blanks = attrs.get('blanks') or []
        numbers = sorted(int(n) for n in _BLANK_RE.findall(attrs['text']))
        if not blanks or numbers != list(range(1, len(blanks) + 1)):
            self._fail('blanks', _(
                "Matndagi {{1}}, {{2}}... joylar soni blanks uzunligiga teng bo'lishi kerak.",
            ))
        if any(not a.strip() for b in blanks for a in b['answers']):
            self._fail('blanks', _("Javoblar bo'sh bo'lmasligi kerak."))


def check_quiz_dates(attrs, quiz=None):
    """Muddat va ochilish vaqti mantiqiy oraliqda; test ochilmasdan turib yopilib qolmasin."""
    for field in ('opens_at', 'due_at'):
        check_ahead(attrs.get(field), field, current=getattr(quiz, field, None))
    if attrs.get('opens_at') or attrs.get('due_at'):
        opens_at = attrs.get('opens_at', getattr(quiz, 'opens_at', None))
        due_at = attrs.get('due_at', getattr(quiz, 'due_at', None))
        if opens_at and due_at and due_at <= opens_at:
            raise serializers.ValidationError({'due_at': _("Muddat ochilish vaqtidan keyin bo'lishi kerak.")})
    return attrs


class QuizCreateSerializer(serializers.ModelSerializer):
    """Faqat kirish validatsiyasi uchun — obyekt yaratish services.create_quiz'da."""

    # `topic` majburiy (model darajasida `blank=True` — faqat eski qatorlar
    # migratsiyada muammosiz qolishi uchun); `title` esa ixtiyoriy — bo'sh
    # bo'lsa frontend ro'yxatda topic'ni ko'rsatadi.
    topic = serializers.CharField(max_length=200, error_messages={
        'required': _("Mavzu bo'sh bo'lishi mumkin emas."),
        'blank': _("Mavzu bo'sh bo'lishi mumkin emas."),
    })
    title = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')
    questions = QuestionWriteSerializer(many=True)
    groups = GroupWriteSerializer(many=True, required=False)
    # Faqat shu o'quvchilarga berish (bo'sh/yo'q = guruhdagi hamma)
    student_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=True)
    time_limit_minutes = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=600)
    max_attempts = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=20)
    questions_per_attempt = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=1000)

    class Meta:
        model = Quiz
        fields = [
            'course', 'subject', 'lesson', 'topic', 'title', 'description', 'due_at', 'opens_at',
            'questions', 'groups', 'student_ids', 'time_limit_minutes', 'max_attempts', 'questions_per_attempt',
        ]
        extra_kwargs = {'description': {'max_length': MAX_NOTE}}

    def validate_questions(self, questions):
        # Bo'sh QORALAMA mumkin: "Yangi test" oynasida "Davom etish" avval savolsiz qoralama yaratadi, savollar keyingi
        # qadamda qo'shiladi. E'lon qilishda (`services.publish_quiz`) kamida 1 ta savol baribir talab qilinadi.
        if not questions and not self.context.get('draft'):
            raise serializers.ValidationError(_("Kamida 1 ta savol bo'lishi kerak."))
        return questions

    def validate(self, attrs):
        return check_quiz_dates(attrs)


# ─── O'qish (ro'yxat / batafsil) ───────────────────────────────────────────


class SubjectLabelMixin(serializers.Serializer):
    subject_label = serializers.CharField(source='get_subject_display', read_only=True)


class ImportSaveSerializer(serializers.Serializer):
    """Import so'rovida `topic` (+ `course` yoki `subject`) berilsa, natija
    preview emas — DARHOL saqlanadigan qoralama test bo'ladi."""

    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all(), required=False, allow_null=True)
    subject = serializers.ChoiceField(choices=Course.Subject.choices, required=False, allow_blank=True)
    topic = serializers.CharField(max_length=200)
    title = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')

    def validate(self, attrs):
        return attrs


class QuizUpdateSerializer(serializers.ModelSerializer):
    """Metadata tahriri + ixtiyoriy `questions` — berilsa, savollar to'liq
    almashtiriladi (yaratishdagi bilan bir xil shakl). Testda urinishlar
    (attempts) bo'lsa, `questions` yuborish services.update_quiz'da rad
    etiladi — natijalarni yo'qotib qo'ymaslik uchun."""

    topic = serializers.CharField(max_length=200, required=False, error_messages={
        'blank': _("Mavzu bo'sh bo'lishi mumkin emas."),
    })
    questions = QuestionWriteSerializer(many=True, required=False)
    groups = GroupWriteSerializer(many=True, required=False)
    # Guruhsiz testni guruhga biriktirish (services.update_quiz tekshiradi)
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all(), required=False)
    student_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=True)
    time_limit_minutes = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=600)
    max_attempts = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=20)
    questions_per_attempt = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=1000)

    class Meta:
        model = Quiz
        fields = [
            'topic', 'title', 'description', 'due_at', 'opens_at', 'questions', 'groups', 'status', 'course', 'student_ids',
            'time_limit_minutes', 'max_attempts', 'questions_per_attempt',
        ]
        extra_kwargs = {
            'title': {'required': False, 'allow_blank': True},
            'description': {'required': False, 'allow_blank': True, 'max_length': MAX_NOTE},
        }

    def validate(self, attrs):
        return check_quiz_dates(attrs, self.instance)

    def validate_questions(self, questions):
        if not questions:
            raise serializers.ValidationError(_("Kamida 1 ta savol bo'lishi kerak."))
        return questions


class QuizAssignSerializer(serializers.Serializer):
    """`POST /quizzes/{id}/assign/` — testni guruhga NUSXALAB berish (asl test o'zgarmaydi)."""

    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all())
    opens_at = serializers.DateTimeField(required=False, allow_null=True)
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    student_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=True)
    time_limit_minutes = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=600)
    max_attempts = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=20)
    questions_per_attempt = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=1000)

    def validate(self, attrs):
        return check_quiz_dates(attrs)


class AudienceMixin(serializers.Serializer):
    """`student_ids`: test faqat shu o'quvchilarga berilgan; `null` — guruhdagi hamma. Faqat o'qituvchi/admin ko'radi."""

    student_ids = serializers.SerializerMethodField()

    def get_student_ids(self, obj):
        user = getattr(self.context.get('request'), 'user', None)
        if user is None or getattr(user, 'role', None) not in ('teacher', 'admin', 'super_admin'):
            return None
        ids = [str(student.pk) for student in obj.assigned_students.all()]  # ro'yxatda oldindan yuklangan
        return ids or None


class QuizRowsSerializer(serializers.ListSerializer):
    """Ro'yxat: savollar soni, auditoriya va o'quvchi holati hamma test uchun oldindan (har testga alohida so'rov emas)."""

    def to_representation(self, data):
        quizzes = list(data.all() if isinstance(data, BaseManager) else data)
        prefetch_related_objects(
            quizzes, Prefetch('questions', queryset=Question.objects.only('id', 'quiz_id', 'order', 'created_at')), 'assigned_students')
        user = getattr(self.context.get('request'), 'user', None)
        if getattr(user, 'role', None) == 'student':
            from . import services

            self.context.setdefault('_take_state', {}).update(services.take_states([q for q in quizzes if q.course_id], user))
        return super().to_representation(quizzes)


class QuizListSerializer(AudienceMixin, SubjectLabelMixin, serializers.ModelSerializer):
    source_quiz_id = serializers.UUIDField(read_only=True)
    question_count = serializers.IntegerField(source='questions.count', read_only=True)
    # O'quvchi uchun (boshqa rollarda null): urinishlar va boshlangan, hali tugamagan vaqtli seans
    attempts_used = serializers.SerializerMethodField()
    attempts_left = serializers.SerializerMethodField()
    session_ends_at = serializers.SerializerMethodField()
    is_closed = serializers.SerializerMethodField()

    def _student_state(self, obj):
        user = getattr(self.context.get('request'), 'user', None)
        if user is None or getattr(user, 'role', None) != 'student' or not obj.course_id:
            return None
        cache = self.context.setdefault('_take_state', {})
        if obj.pk not in cache:
            from . import services

            cache[obj.pk] = services.take_state(obj, user)
        return cache[obj.pk]

    def get_attempts_used(self, obj):
        state = self._student_state(obj)
        return state['used'] if state else None

    def get_attempts_left(self, obj):
        state = self._student_state(obj)
        return state['left'] if state else None

    def get_session_ends_at(self, obj):
        state = self._student_state(obj)
        if not state or state['closed']:
            return None
        session = state['session']
        return session.ends_at if session else None

    def get_is_closed(self, obj):
        """Muddati o'tgan — "Yechish"/"Davom etish" tugmasi ko'rsatilmaydi. O'quvchi bo'lmaganda ham muddatga qarab."""
        from . import services

        state = self._student_state(obj)
        return state['closed'] if state else services.deadline_passed(obj)

    class Meta:
        list_serializer_class = QuizRowsSerializer
        model = Quiz
        fields = [
            'id', 'course', 'subject', 'subject_label', 'lesson', 'status', 'topic', 'title', 'description',
            'due_at', 'opens_at', 'is_closed', 'question_count', 'student_ids', 'time_limit_minutes', 'max_attempts',
            'questions_per_attempt', 'attempts_used', 'attempts_left', 'session_ends_at', 'created_at', 'source_quiz_id',
        ]


class GroupReadSerializer(serializers.ModelSerializer):
    """Guruh materiali — o'quvchiga ham, o'qituvchiga ham bir xil ko'rinadi
    (javob kaliti yo'q). `audio_url` — to'liq (absolyut) manzil, frontend boshqa
    domenda turadi."""

    audio_url = serializers.SerializerMethodField()

    class Meta:
        model = QuestionGroup
        fields = ['id', 'order', 'title', 'passage', 'audio_url']

    def get_audio_url(self, group):
        if not group.audio:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(group.audio.url) if request else group.audio.url


class GroupStaffSerializer(GroupReadSerializer):
    """O'qituvchi/admin ko'rinishi: o'quvchi ko'rmaydigan audio skripti (`transcript`) ham bor."""

    class Meta(GroupReadSerializer.Meta):
        fields = GroupReadSerializer.Meta.fields + ['transcript']


class OptionTakeSerializer(serializers.ModelSerializer):
    """O'quvchi/ota-ona ko'radi — `is_correct` YO'Q (javob oldindan ko'rinmasin)."""

    class Meta:
        model = Option
        fields = ['id', 'text', 'order']


class QuestionTakeSerializer(serializers.Serializer):
    """O'quvchi ko'rinishi: javob kaliti YO'Q; matching o'ng tomoni va ordering
    elementlari har so'rovda aralashtiriladi."""

    def to_representation(self, question):
        data = {
            'id': question.id, 'type': question.type, 'text': question.text,
            'text_after': question.text_after, 'image': _question_image_url(question, self.context),
            'points': question.points, 'order': question.order, 'group': question.group_id,
            'options': [],
        }
        key = question.answer_key or {}
        options = list(question.options.all())
        # `seed` berilsa (quizlar: o'quvchi + urinish bo'yicha) tartib bitta urinishda o'zgarmaydi, yangi urinishda boshqacha;
        # berilmasa (masalan imtihon) — har so'rovda tasodifiy
        seed = self.context.get('seed')
        rng = random.Random(f'{seed}:{question.id}') if seed else random
        if question.type in (T.SINGLE, T.MULTIPLE):
            shuffled = options[:]
            if seed:
                rng.shuffle(shuffled)  # to'g'ri javob doim bir joyda turmasin
            data['options'] = OptionTakeSerializer(shuffled, many=True).data
        elif question.type == T.ORDERING:
            shuffled = options[:]
            rng.shuffle(shuffled)
            data['options'] = [{'id': o.id, 'text': o.text} for o in shuffled]
        elif question.type == T.MATCHING:
            pairs = key.get('pairs', [])
            right = [{'id': p['right_id'], 'text': p['right']} for p in pairs]
            rng.shuffle(right)
            data['pairs_left'] = [{'id': p['left_id'], 'text': p['left']} for p in pairs]
            data['pairs_right'] = right
        elif question.type == T.FILL_BLANK:
            data['blank_count'] = len(key.get('blanks', []))
        elif question.type == T.ESSAY:
            data['min_words'] = key.get('min_words', 0)
        return data


class QuizTakeSerializer(SubjectLabelMixin, serializers.ModelSerializer):
    """O'quvchi ko'rinishi. Savollar va variantlar shu o'quvchining shu urinishi uchun aralashtirilgan (urinish davomida o'zgarmaydi),
    `questions_per_attempt` bo'lsa shundan N tasi. Vaqt chegarali testda `POST /quizzes/<id>/start/` dan oldin savollar yashirin
    (`needs_start: true`), urinishlar tugagan bo'lsa ham."""

    questions = serializers.SerializerMethodField()
    groups = GroupReadSerializer(many=True, read_only=True)
    attempts_used = serializers.SerializerMethodField()
    attempts_left = serializers.SerializerMethodField()
    started_at = serializers.SerializerMethodField()
    ends_at = serializers.SerializerMethodField()
    needs_start = serializers.SerializerMethodField()
    question_count = serializers.SerializerMethodField()
    # `due_at` o'tgan (va muddatdan oldin boshlangan urinish yo'q) — savollar yashirin, start/topshirish 400 `quiz_closed`
    is_closed = serializers.SerializerMethodField()

    class Meta:
        model = Quiz
        fields = [
            'id', 'course', 'subject', 'subject_label', 'lesson', 'status', 'topic', 'title', 'description',
            'due_at', 'opens_at', 'time_limit_minutes', 'max_attempts', 'questions_per_attempt',
            'attempts_used', 'attempts_left', 'started_at', 'ends_at', 'needs_start', 'is_closed', 'question_count', 'groups',
            'questions',
        ]

    def _state(self, obj):
        cache = self.__dict__.setdefault('_state_cache', {})
        if obj.pk not in cache:
            from . import services

            cache[obj.pk] = services.take_state(obj, self.context['request'].user)
        return cache[obj.pk]

    def _hidden(self, obj) -> bool:
        state = self._state(obj)
        return state['needs_start'] or state['exhausted'] or state['closed']

    def get_is_closed(self, obj):
        return self._state(obj)['closed']

    def get_questions(self, obj):
        if self._hidden(obj):
            return []
        from . import services

        user = self.context['request'].user
        state = self._state(obj)
        planned = services.plan_questions(obj, user, state['used'])
        return QuestionTakeSerializer(planned, many=True, context={**self.context, 'seed': state['seed']}).data

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self._hidden(instance):
            data['groups'] = []  # matn/audio ham test boshlangunicha yashirin
        return data

    def get_question_count(self, obj):
        """Shu urinishda tushadigan savollar soni — test boshlanmagan (`needs_start`) bo'lsa ham."""
        from . import services

        return len(services.plan_questions(obj, self.context['request'].user, self._state(obj)['used']))

    def get_attempts_used(self, obj):
        return self._state(obj)['used']

    def get_attempts_left(self, obj):
        return self._state(obj)['left']

    def get_started_at(self, obj):
        session = self._state(obj)['session']
        return session.started_at if session else None

    def get_ends_at(self, obj):
        session = self._state(obj)['session']
        return session.ends_at if session else None

    def get_needs_start(self, obj):
        return self._state(obj)['needs_start']


class OptionDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = Option
        fields = ['id', 'text', 'is_correct', 'order']


class QuestionDetailSerializer(serializers.Serializer):
    """Faqat o'qituvchi/admin uchun — javob kaliti bilan (yaratishdagi shakl)."""

    def to_representation(self, question):
        data = {
            'id': question.id, 'type': question.type, 'text': question.text,
            'text_after': question.text_after,
            'image': {'id': question.image_id, 'url': _question_image_url(question, self.context)} if question.image_id else None,
            'points': question.points, 'order': question.order, 'group': question.group_id,
            'options': [],
        }
        key = question.answer_key or {}
        options = list(question.options.all())
        qtype = question.type
        if qtype in (T.SINGLE, T.MULTIPLE):
            data['options'] = OptionDetailSerializer(options, many=True).data
        elif qtype == T.TRUE_FALSE:
            data['correct_bool'] = key.get('correct_bool')
        elif qtype == T.NUMERIC:
            data['accepted_answers'] = key.get('accepted_answers', [])
            data['tolerance'] = key.get('tolerance', 0)
        elif qtype == T.TEXT:
            data['accepted_answers'] = key.get('accepted_answers', [])
            data['case_sensitive'] = key.get('case_sensitive', False)
        elif qtype == T.MATCHING:
            data['pairs'] = [{'left': p['left'], 'right': p['right']} for p in key.get('pairs', [])]
        elif qtype == T.ORDERING:
            data['items'] = [o.text for o in options]
        elif qtype == T.FILL_BLANK:
            data['blanks'] = key.get('blanks', [])
        elif qtype == T.ESSAY:
            data['min_words'] = key.get('min_words', 0)
        return data


class QuizDetailSerializer(AudienceMixin, SubjectLabelMixin, serializers.ModelSerializer):
    source_quiz_id = serializers.UUIDField(read_only=True)
    """Faqat o'qituvchi/admin uchun — to'g'ri javoblar bilan (javob kaliti)."""

    questions = QuestionDetailSerializer(many=True, read_only=True)
    groups = GroupStaffSerializer(many=True, read_only=True)

    class Meta:
        model = Quiz
        fields = [
            'id', 'course', 'subject', 'subject_label', 'lesson', 'status', 'topic', 'title', 'description',
            'due_at', 'opens_at', 'student_ids', 'time_limit_minutes', 'max_attempts', 'questions_per_attempt',
            'groups', 'questions', 'created_at', 'source_quiz_id',
        ]


# ─── Topshirish (o'quvchi) ─────────────────────────────────────────────────


class PairAnswerSerializer(serializers.Serializer):
    left = serializers.CharField()
    right = serializers.CharField()


class AnswerSubmitSerializer(serializers.Serializer):
    """Bitta savolga javob — faqat savol turiga mos maydon o'qiladi
    (eski format `selected_option` `single` bilan bir xil)."""

    question = serializers.PrimaryKeyRelatedField(queryset=Question.objects.all())
    selected_option = serializers.PrimaryKeyRelatedField(
        queryset=Option.objects.all(), required=False, allow_null=True,
    )
    selected_options = serializers.PrimaryKeyRelatedField(
        queryset=Option.objects.all(), many=True, required=False,
    )
    value_bool = serializers.BooleanField(required=False, allow_null=True)
    value_text = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, trim_whitespace=False,
    )
    pairs = PairAnswerSerializer(many=True, required=False)
    order = serializers.ListField(child=serializers.CharField(), required=False)
    blanks = serializers.ListField(child=serializers.CharField(allow_blank=True), required=False)


class AttemptSubmitSerializer(serializers.Serializer):
    answers = AnswerSubmitSerializer(many=True)
    # Testni yechishga ketgan vaqt (soniya) — ixtiyoriy; natijalar jadvalida "Vaqt" ustuni uchun
    duration_seconds = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=24 * 3600)

    def validate_answers(self, answers):
        if not answers:
            raise serializers.ValidationError(_("Kamida 1 ta javob yuborilishi kerak."))
        return answers


class AnswerResultSerializer(serializers.ModelSerializer):
    question_text = serializers.CharField(source='question.text', read_only=True)
    question_type = serializers.CharField(source='question.type', read_only=True)
    points = serializers.IntegerField(source='question.points', read_only=True)
    selected_option_text = serializers.CharField(
        source='selected_option.text', read_only=True, default=None,
    )
    correct_option = serializers.SerializerMethodField()
    given_display = serializers.SerializerMethodField()
    correct_display = serializers.SerializerMethodField()

    class Meta:
        model = AnswerResponse
        fields = [
            'question', 'question_text', 'question_type', 'points', 'earned_points',
            'is_correct', 'given_display', 'correct_display',
            'selected_option', 'selected_option_text', 'correct_option',
        ]

    def get_correct_option(self, obj):
        if obj.question.type != T.SINGLE:
            return None
        correct = next((o for o in obj.question.options.all() if o.is_correct), None)
        return {'id': correct.id, 'text': correct.text} if correct else None

    def get_given_display(self, obj):
        if obj.given_display is not None:
            return obj.given_display
        return obj.selected_option.text if obj.selected_option_id else None

    def get_correct_display(self, obj):
        return grading.correct_display(obj.question)


class AttemptResultSerializer(serializers.ModelSerializer):
    """Topshirgandan keyingi natija — har bir savol bo'yicha to'g'ri/xato va
    to'g'ri javob ochiladi (qayta urinishda yaxshilash uchun o'rganish)."""

    answers = AnswerResultSerializer(many=True, read_only=True)
    correct_count = serializers.SerializerMethodField()
    question_count = serializers.SerializerMethodField()

    class Meta:
        model = QuizAttempt
        fields = [
            'id', 'quiz', 'student', 'score', 'max_score', 'created_at', 'duration_seconds',
            'correct_count', 'question_count', 'answers',
        ]

    def get_correct_count(self, obj) -> int:
        return sum(1 for a in obj.answers.all() if a.is_correct and a.question.type != Question.Type.ESSAY)

    def get_question_count(self, obj) -> int:
        return sum(1 for a in obj.answers.all() if a.question.type != Question.Type.ESSAY)


class AttemptListSerializer(serializers.ModelSerializer):
    """`attempt_no` — shu o'quvchining shu testdagi nechanchi urinishi (sana bo'yicha); view `Window` bilan to'ldiradi."""

    student_name = serializers.CharField(source='student.username', read_only=True)
    student_full_name = serializers.SerializerMethodField()
    student_avatar_url = serializers.SerializerMethodField()
    attempt_no = serializers.SerializerMethodField()
    correct_count = serializers.SerializerMethodField()
    question_count = serializers.SerializerMethodField()
    answers = serializers.SerializerMethodField()

    class Meta:
        model = QuizAttempt
        fields = [
            'id', 'quiz', 'student', 'student_name', 'student_full_name', 'student_avatar_url', 'attempt_no',
            'score', 'max_score', 'created_at', 'duration_seconds', 'correct_count', 'question_count', 'answers',
        ]

    def get_answers(self, obj):
        """Savol-savol natija (o'quvchi/ota-onada doim; o'qituvchida `?include=answers` bilan)."""
        if not self.context.get('with_answers'):
            return None
        return [{
            'question_id': str(a.question_id), 'order': a.question.order, 'label': ' '.join((a.question.text or '').split())[:120],
            'type': a.question.type, 'is_correct': a.is_correct, 'earned_points': a.earned_points, 'given': a.given_display,
        } for a in obj.answers.all()]

    def get_correct_count(self, obj) -> int:
        # View `Subquery` bilan to'ldiradi (har urinish uchun alohida so'rov ketmasligi uchun)
        return getattr(obj, 'correct_n', None) or 0

    def get_question_count(self, obj) -> int:
        return getattr(obj, 'question_n', None) or 0

    def get_student_full_name(self, obj) -> str:
        return obj.student.get_full_name() or obj.student.username

    def get_student_avatar_url(self, obj):
        avatar = obj.student.avatar
        if not avatar:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(avatar.url) if request else avatar.url

    def get_attempt_no(self, obj):
        return getattr(obj, 'attempt_no', None)


# ─── AI bilan test yaratish (tashqi Test-creator) ──────────────────────────


class AiQuizCreateSerializer(serializers.Serializer):
    """Multipart: material fayli (`file`) + sozlamalar. Guruh (`course`) yoki fan (`subject`) shart."""

    # Mavzu ixtiyoriy: material (fayl/matn) bo'lsa bo'sh qoldirish mumkin — AI materialning o'zidan savol tuzadi
    topic = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')
    title = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')
    # Bo'sh = imtihon qoidalari bo'yicha AI generator (asosiy); berilsa — Test-creator (eski yo'l)
    standard = serializers.ChoiceField(choices=AiQuizJob.Standard.choices, required=False, allow_blank=True, default='')
    rules_text = serializers.CharField(max_length=30000, required=False, allow_blank=True, default='')
    material_text = serializers.CharField(max_length=130000, required=False, allow_blank=True, default='')
    exam_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default='')
    # 0 = avto: imtihonning o'z savol soni (imtihon nomi/qoidalari berilganda)
    question_count = serializers.IntegerField(min_value=0, max_value=200, default=0)
    # Test tili: uz | uz_cyrl | ru | en. Bo'sh = avtomatik (uzbmb -> uz, ielts/sat -> en; AI generatorda — material tili)
    language = serializers.ChoiceField(choices=AiQuizJob.Language.choices, required=False, allow_blank=True, default='')
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all(), required=False, allow_null=True)
    subject = serializers.ChoiceField(choices=Course.Subject.choices, required=False, allow_blank=True, default='')


class AiQuizJobSerializer(serializers.ModelSerializer):
    """`quiz` — tayyor bo'lganda qoralama testning id'si (`GET /quizzes/{id}/`)."""

    class Meta:
        model = AiQuizJob
        fields = [
            'id', 'status', 'topic', 'title', 'standard', 'language', 'mode', 'question_count', 'course', 'subject',
            'source_name', 'rules_name', 'exam_name', 'summary', 'quiz', 'error', 'warnings', 'created_at', 'updated_at',
        ]
        read_only_fields = fields

    mode = serializers.SerializerMethodField()

    def get_mode(self, obj) -> str:
        """`rules` — imtihon qoidalari bo'yicha, `simple` — oddiy variantli, `test_creator` — eski yo'l."""
        if obj.standard:
            return 'test_creator'
        return 'rules' if (obj.rules_name or obj.rules_text or obj.exam_name) else 'simple'
