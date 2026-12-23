"""Admin panel hisob-kitoblari: o'qituvchi ko'rsatkichlari, tariflar, obunalar, e'tibor/bildirishnomalar.

Hamma sanalar Toshkent vaqtida (`settings.TIME_ZONE`). "Bugun" — `today()`.
"""
import calendar
import secrets
import string
from collections import defaultdict
from contextvars import ContextVar
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, F, Max, Sum, Window
from django.db.models.functions import RowNumber
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.accounts.models import User
from apps.core import audit
from apps.core.text import clean_text
from apps.lessons.models import Course, Enrollment, Lesson

from .models import (
    PAID_PLANS, PLAN_ORDER, AdminNotificationRead, Plan, PlanPayment, PlanSnapshot, TeacherSubscription,
)

MAX_LIMIT = 1_000_000  # tarif chegarasi (o'quvchi, guruh, guruh sig'imi)
SOURCES = ('instagram', 'telegram', 'referral', 'other')


class Conflict(APIException):
    status_code = 409
    default_code = 'conflict'
    default_detail = _("Holat ziddiyati.")


def today() -> date:
    return timezone.localdate()


def iso(dt):
    """Sana-vaqt: Toshkent vaqtida, `+05:00` bilan (UTC `Z` EMAS)."""
    return timezone.localtime(dt).isoformat(timespec='seconds') if dt else None


def day(d):
    return d.isoformat() if d else None


def add_months(d: date, months: int) -> date:
    """31-yanvar + 1 oy = 28-fevral (oyning oxirgi kuni moslashadi)."""
    month_index = d.month - 1 + months
    year, month = d.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def full_name(user) -> str:
    return (user.get_full_name() or '').strip() or user.username


# Joriy so'rov (rasm manzili to'liq — `https://backend.../media/...` — bo'lishi uchun; admin panel boshqa domenda turadi)
_request_var: ContextVar = ContextVar('adminpanel_request', default=None)


def set_request(request) -> None:
    _request_var.set(request)


def absolute_url(path: str) -> str:
    request = _request_var.get()
    return request.build_absolute_uri(path) if request is not None else path


def avatar_url(user) -> str | None:
    """Foydalanuvchi rasmi (to'liq manzil) yoki `None`."""
    avatar = getattr(user, 'avatar', None)
    if not avatar:
        return None
    try:
        url = avatar.url
    except ValueError:
        return None
    return absolute_url(url)


# ── Tariflar ─────────────────────────────────────────────────────────────────

def plans_by_key() -> dict:
    return {p.key: p for p in Plan.objects.all()}


def demo_trial_days(plans=None) -> int:
    return (plans or plans_by_key())['demo'].trial_days or 7


def ensure_subscription(teacher: User, *, plans=None, source: str = 'other', trial_from: date | None = None) -> TeacherSubscription:
    """Har o'qituvchida obuna bor: yo'q bo'lsa DEMO tarifda yaratiladi (sinov `joined_at` dan; yangi tasdiqlanganda `trial_from=bugun`)."""
    sub = TeacherSubscription.objects.filter(teacher=teacher).select_related('plan').first()
    if sub is not None:
        return sub
    plans = plans or plans_by_key()
    start = trial_from or timezone.localtime(teacher.date_joined).date()
    return TeacherSubscription.objects.get_or_create(teacher=teacher, defaults={  # parallel so'rov bo'lsa ikkinchisi tayyorini oladi
        'plan': plans['demo'], 'source': source, 'joined_at': timezone.localtime(teacher.date_joined).date(),
        'trial_started_at': start, 'trial_ends_at': start + timedelta(days=demo_trial_days(plans)),
    })[0]


def _locked_subscription(teacher: User) -> TeacherSubscription:
    """To'lov va muddat amallari uchun (chaqiruvchi atomic ichida): ikki admin (yoki ikki marta bosish) bir-birining oyini yo'qotmasin."""
    ensure_subscription(teacher)
    return TeacherSubscription.objects.select_for_update(of=('self',)).select_related('plan').get(teacher=teacher)


def teachers_qs(*, approved: bool | None = True):
    qs = User.objects.filter(role=User.Role.TEACHER, is_active=True)
    if approved is not None:
        qs = qs.filter(is_approved=approved)
    return qs


def ensure_all_subscriptions() -> dict:
    """Barcha tasdiqlangan o'qituvchilarning obunasini (yo'q bo'lsa demo bilan) yaratib, {teacher_id: sub} qaytaradi."""
    plans = plans_by_key()
    existing = {s.teacher_id: s for s in TeacherSubscription.objects.select_related('plan')}
    for teacher in teachers_qs().exclude(pk__in=existing.keys()):
        existing[teacher.pk] = ensure_subscription(teacher, plans=plans)
    return existing


def teacher_metrics() -> dict:
    """{teacher_id: {groups, students, minutes, lessons}} — bir necha yig'ma so'rov bilan."""
    metrics = defaultdict(lambda: {'groups': 0, 'students': 0, 'minutes': 0, 'lessons': 0})
    for row in Course.objects.values('teacher_id').annotate(n=Count('id')):
        metrics[row['teacher_id']]['groups'] = row['n']
    approved = Enrollment.objects.filter(status=Enrollment.Status.APPROVED)
    for row in approved.values('course__teacher_id').annotate(n=Count('student_id', distinct=True)):
        metrics[row['course__teacher_id']]['students'] = row['n']
    done = Lesson.objects.filter(status=Lesson.Status.FINISHED)
    for row in done.values('course__teacher_id').annotate(n=Count('id'), minutes=Sum('duration_min')):
        metrics[row['course__teacher_id']]['lessons'] = row['n']
        metrics[row['course__teacher_id']]['minutes'] = row['minutes'] or 0
    return metrics


def with_attendance(lessons):
    """Har darsga `enrolled` (dars paytidagi tarkib) va `attended` (shu tarkibdan kirganlar): platformadagi yagona davomat qoidasi."""
    from apps.lessons.selectors import with_attended_members, with_enrolled_at_lesson

    return with_attended_members(with_enrolled_at_lesson(lessons, 'enrolled'), 'attended')


def hours(minutes) -> float:
    return round((minutes or 0) / 60, 1)


def trial_days_left(sub: TeacherSubscription):
    if sub.plan.key != 'demo' or not sub.trial_ends_at:
        return None
    return (sub.trial_ends_at - today()).days


def plan_teacher(teacher: User, sub: TeacherSubscription, metrics: dict) -> dict:
    m = metrics[teacher.pk]
    demo = sub.plan.key == 'demo'
    return {
        'id': str(teacher.pk), 'name': full_name(teacher), 'avatarUrl': avatar_url(teacher), 'subject': teacher.subject or '',
        'phone': teacher.phone or '', 'planId': sub.plan.key, 'groups': m['groups'], 'students': m['students'], 'hoursTaught': hours(m['minutes']),
        'lessonsCount': m['lessons'], 'activeUntil': None if demo else day(sub.paid_until),
        'trialEndsAt': day(sub.trial_ends_at) if demo else None, 'trialDaysLeft': trial_days_left(sub),
    }


def plan_dict(plan: Plan, subs: list, metrics: dict) -> dict:
    """`subs` — shu tarifdagi obunalar. Faqat faol va tasdiqlangan o'qituvchilar sanaladi (umumiy ko'rinish bilan bir xil)."""
    counted = set(teachers_qs().values_list('pk', flat=True))
    subs = [s for s in subs if s.teacher_id in counted]
    teacher_ids = [s.teacher_id for s in subs]
    students = sum(metrics[t]['students'] for t in teacher_ids)
    minutes = sum(metrics[t]['minutes'] for t in teacher_ids)
    stats = {
        'teacherCount': len(subs), 'activeGroups': sum(metrics[t]['groups'] for t in teacher_ids), 'students': students,
        'hoursTaught': hours(minutes), 'revenueMonthly': mrr_of({s.teacher_id: s for s in subs}), 'activeTrials': 0, 'conversionRate': None,
    }
    if plan.key == 'demo':
        stats['activeTrials'] = sum(1 for s in subs if s.trial_ends_at and s.trial_ends_at >= today())
        converted = TeacherSubscription.objects.exclude(plan__key='demo').filter(trial_started_at__isnull=False).count()
        total = converted + len(subs)
        stats['conversionRate'] = round(converted / total * 100, 1) if total else None
    return {
        'id': plan.key, 'name': plan.name, 'priceMonthly': plan.price_monthly, 'trialDays': plan.trial_days if plan.key == 'demo' else None,
        'limits': {'maxStudents': plan.max_students, 'maxGroups': plan.max_groups, 'groupSize': plan.group_size}, 'stats': stats,
    }


def all_plan_dicts(subs_by_teacher: dict, metrics: dict) -> list:
    plans = plans_by_key()
    grouped = defaultdict(list)
    for sub in subs_by_teacher.values():
        grouped[sub.plan.key].append(sub)
    return [plan_dict(plans[key], grouped[key], metrics) for key in PLAN_ORDER if key in plans]


def recommended_plan(students: int, groups: int, plans=None):
    """Joriy o'quvchi va guruhlari sig'adigan ENG ARZON pullik tarif; hech biriga sig'masa — business."""
    plans = plans or plans_by_key()
    for key in PAID_PLANS:
        plan = plans[key]
        if (plan.max_students is None or students <= plan.max_students) and (plan.max_groups is None or groups <= plan.max_groups):
            return key
    return 'business'


def limit_state(sub: TeacherSubscription, m: dict):
    """Pullik tarifda limitga yaqinlik: ('groups'|'students', foiz) yoki None. Guruh limiti to'lgan -> 100%."""
    plan = sub.plan
    if plan.key == 'demo':
        return None
    if plan.max_groups is not None and m['groups'] >= plan.max_groups:
        return 'groups', 100
    if plan.max_students:
        pct = int(m['students'] * 100 / plan.max_students)
        if pct >= 90:
            return 'students', pct
    return None


# ── "Bugun e'tibor talab qiladi" ─────────────────────────────────────────────

def attention_items(teachers: dict, subs: dict, metrics: dict) -> list:
    items = []
    for tid, teacher in teachers.items():
        sub, m = subs[tid], metrics[tid]
        plan = sub.plan
        subject = teacher.subject or ''
        base = {'teacherId': str(tid), 'teacherName': full_name(teacher), 'planId': plan.key}
        if plan.key == 'demo':
            left = trial_days_left(sub)
            if left is None:
                continue
            if left <= 0:
                status = {'label': 'Muddati tugagan', 'tone': 'danger'}
            else:
                status = {'label': f'{left} kun qoldi', 'tone': 'danger' if left <= 2 else 'demo'}
            items.append({**base, 'id': f'demo-{tid}', 'kind': 'demo', 'detail': f'Demo, {subject}'.rstrip(', '), 'status': status})
            continue
        limit = limit_state(sub, m)
        if limit:
            kind, pct = limit
            prefix = f'{plan.name}, {subject}' if subject else plan.name
            detail = (f'{prefix} — {m["groups"]} / {plan.max_groups} guruh to‘lgan' if kind == 'groups'
                      else f'{prefix} — {m["students"]} / {plan.max_students} o‘quvchi')
            tone = 'danger' if pct >= 100 else 'warning'
            items.append({**base, 'id': f'limit-{tid}', 'kind': 'limit', 'detail': detail, 'status': {'label': f'{pct}% limit', 'tone': tone}})
        if sub.paid_until:
            left = (sub.paid_until - today()).days
            if left <= 5:
                status = ({'label': 'To‘lov kechikdi', 'tone': 'danger'} if left < 0
                          else {'label': f'{left} kun qoldi', 'tone': 'danger' if left <= 1 else 'warning'})
                items.append({**base, 'id': f'payment-{tid}', 'kind': 'payment', 'detail': f'{plan.name}, to‘lov: {day(sub.paid_until)}',
                              'status': status})
    return items


# ── Bildirishnomalar (hodisalardan hisoblanadi) ──────────────────────────────

_KIND_ORDER = {'payment': 0, 'demo': 1, 'limit': 2}
_UPGRADE = {'start': 'pro', 'pro': 'business', 'business': None}


def notification_items(teachers: dict, subs: dict, metrics: dict) -> list:
    """Barqaror `id` bilan: bir hodisa — bir id (admin "o'qigan" belgisi yo'qolmasin). Qaytaradi: [dict, createdAt-date]."""
    plans = plans_by_key()
    now_day = today()
    out = []
    for tid, teacher in teachers.items():
        sub, m = subs[tid], metrics[tid]
        name = full_name(teacher)
        base = {'teacherId': str(tid), 'teacherName': name, 'planId': sub.plan.key, 'read': False}
        if sub.plan.key == 'demo' and sub.trial_ends_at:
            left = (sub.trial_ends_at - now_day).days
            target = recommended_plan(m['students'], m['groups'], plans)
            for threshold in (5, 2):
                if left <= threshold:
                    due = sub.trial_ends_at - timedelta(days=threshold)
                    out.append(({**base, 'id': f'demo-{tid}-{sub.trial_ends_at}-{threshold}', 'kind': 'demo', 'expired': left <= 0,
                                 'title': f'Demo muddati tugayapti — {name}', 'body': f'Sinov {day(sub.trial_ends_at)} da tugaydi.',
                                 'status': ({'label': 'Tugagan', 'tone': None} if left <= 0 else
                                            {'label': f'{left} kun qoldi', 'tone': 'danger' if left <= 2 else 'demo'}),
                                 'action': 'convert', 'targetPlanId': target}, min(due, now_day)))
            if left <= 0:
                out.append(({**base, 'id': f'demo-{tid}-{sub.trial_ends_at}-expired', 'kind': 'demo', 'expired': True,
                             'title': f'Demo muddati tugadi — {name}', 'body': 'Pullik tarifga o‘tkazing yoki sinovni uzaytiring.',
                             'status': {'label': 'Tugagan', 'tone': None}, 'action': 'convert', 'targetPlanId': target},
                            sub.trial_ends_at))
        elif sub.plan.key != 'demo':
            if sub.paid_until:
                left = (sub.paid_until - now_day).days
                for threshold in (7, 3):
                    if left <= threshold:
                        due = sub.paid_until - timedelta(days=threshold)
                        out.append(({**base, 'id': f'payment-{tid}-{sub.paid_until}-{threshold}', 'kind': 'payment', 'expired': False,
                                     'title': f'To‘lov muddati tugayapti — {name}', 'body': f'{sub.plan.name} tarifi {day(sub.paid_until)} da tugaydi.',
                                     'status': ({'label': 'To‘lov kechikdi', 'tone': 'danger'} if left < 0 else
                                                {'label': f'{left} kun qoldi', 'tone': 'danger' if left <= 1 else 'warning'}),
                                     'action': 'extend', 'targetPlanId': None}, min(due, now_day)))
            limit = limit_state(sub, m)
            if limit:
                kind, pct = limit
                out.append(({**base, 'id': f'limit-{tid}-{sub.plan.key}-{kind}', 'kind': 'limit', 'expired': False,
                             'title': f'Tarif limiti to‘lyapti — {name}',
                             'body': (f'{m["groups"]} / {sub.plan.max_groups} guruh' if kind == 'groups' else f'{m["students"]} / {sub.plan.max_students} o‘quvchi'),
                             'status': {'label': f'{pct}% limit', 'tone': 'danger' if pct >= 100 else 'warning'},
                             'action': 'upgrade', 'targetPlanId': _UPGRADE[sub.plan.key]}, now_day))
    out.sort(key=lambda row: (-row[1].toordinal(), _KIND_ORDER[row[0]['kind']]))
    return out


def notification_feed(admin: User) -> dict:
    subs = ensure_all_subscriptions()
    teachers = {t.pk: t for t in teachers_qs()}
    metrics = teacher_metrics()
    read = set(AdminNotificationRead.objects.filter(admin=admin).values_list('key', flat=True))
    items = []
    for row, created in notification_items(teachers, {k: subs[k] for k in teachers}, metrics):
        items.append({**row, 'createdAt': day(created), 'read': row['id'] in read})
    return {'items': items, 'unreadCount': sum(1 for i in items if not i['read'])}


def mark_notifications_read(admin: User, ids) -> None:
    if not isinstance(ids, list) or any(not isinstance(i, str) or not i or len(i) > 160 for i in ids):
        raise ValidationError({'ids': _("Matnlar ro'yxati bo'lishi kerak.")})
    for key in set(ids[:500]):
        AdminNotificationRead.objects.get_or_create(admin=admin, key=key)


# ── Obuna amallari ───────────────────────────────────────────────────────────

def get_teacher(teacher_id) -> User:
    try:
        return User.objects.get(pk=teacher_id, role=User.Role.TEACHER)
    except (User.DoesNotExist, ValueError, TypeError):
        raise NotFound(_("O'qituvchi topilmadi."))


def teacher_dict(teacher: User, sub: TeacherSubscription | None = None) -> dict:
    sub = sub or ensure_subscription(teacher)
    return plan_teacher(teacher, sub, teacher_metrics())


def _plan_for(sub: TeacherSubscription) -> dict:
    plan = sub.plan
    subs = list(TeacherSubscription.objects.filter(plan=plan).select_related('plan'))
    return plan_dict(plan, subs, teacher_metrics())


@transaction.atomic
def move_plan(*, teacher_id, plan_id, months, admin: User | None = None, request=None) -> dict:
    teacher = get_teacher(teacher_id)
    if plan_id not in PAID_PLANS:
        raise ValidationError({'planId': _("start, pro yoki business bo'lishi kerak.")})
    if months not in (1, 3, 6) or isinstance(months, bool):
        raise ValidationError({'months': _("1, 3 yoki 6 bo'lishi kerak.")})
    sub = _locked_subscription(teacher)
    plan = plans_by_key()[plan_id]
    previous = sub.plan.key
    start = today()
    sub.plan, sub.activated_at, sub.paid_until = plan, start, add_months(start, months)
    sub.months_paid += months
    sub.total_paid += plan.price_monthly * months
    sub.trial_ends_at = None  # sinov maydonlari tozalanadi (`trial_started_at` konversiya hisobi uchun qoladi)
    sub.save()
    PlanPayment.objects.create(teacher=teacher, plan=plan, months=months, amount=plan.price_monthly * months,
                               activated_at=start, paid_until=sub.paid_until, kind=PlanPayment.Kind.MOVE_PLAN)
    audit.record(action='subscription.move_plan', actor=admin, target=teacher, request=request,
                 meta={'from': previous, 'to': plan.key, 'months': months, 'paid_until': day(sub.paid_until)})
    return {'teacher': teacher_dict(teacher, sub), 'plan': _plan_for(sub)}


@transaction.atomic
def extend_subscription(*, teacher_id, months, admin: User | None = None, request=None) -> dict:
    """Pullik obunani uzaytiradi (tarif o'zgarmaydi). `move-plan` obunani BUGUNDAN boshlaydi; bu esa yangi oylarni joriy
    muddat tugaydigan kundan qo'shadi, muddat tugagan (kechikkan) bo'lsa — bugundan. Demo o'qituvchi uchun 409."""
    teacher = get_teacher(teacher_id)
    if isinstance(months, bool) or months not in (1, 3, 6):
        raise ValidationError({'months': _("1, 3 yoki 6 bo'lishi kerak.")})
    sub = _locked_subscription(teacher)
    if sub.plan.key not in PAID_PLANS:
        raise Conflict(_("Demo o'qituvchi obunasini uzaytirib bo'lmaydi: avval tarifga o'tkazing."))
    start = today()
    base = sub.paid_until if sub.paid_until and sub.paid_until >= start else start
    sub.paid_until = add_months(base, months)
    sub.months_paid += months
    sub.total_paid += sub.plan.price_monthly * months
    sub.save(update_fields=['paid_until', 'months_paid', 'total_paid', 'updated_at'])
    PlanPayment.objects.create(teacher=teacher, plan=sub.plan, months=months, amount=sub.plan.price_monthly * months,
                               activated_at=start, paid_until=sub.paid_until, kind=PlanPayment.Kind.EXTEND)
    audit.record(action='subscription.extend', actor=admin, target=teacher, request=request,
                 meta={'plan': sub.plan.key, 'months': months, 'paid_until': day(sub.paid_until)})
    return teacher_dict(teacher, sub)


@transaction.atomic
def extend_trial(*, teacher_id, days, admin: User | None = None, request=None) -> dict:
    teacher = get_teacher(teacher_id)
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 365:
        raise ValidationError({'days': _("1 dan 365 gacha butun son bo'lishi kerak.")})
    sub = _locked_subscription(teacher)
    if sub.plan.key != 'demo':
        raise Conflict(_('Faqat demo muddatini uzaytirish mumkin.'))
    base = sub.trial_ends_at if sub.trial_ends_at and sub.trial_ends_at >= today() else today()  # tugagan bo'lsa — bugundan
    sub.trial_ends_at = base + timedelta(days=days)
    sub.save(update_fields=['trial_ends_at', 'updated_at'])
    audit.record(action='subscription.extend_trial', actor=admin, target=teacher, request=request,
                 meta={'days': days, 'trial_ends_at': day(sub.trial_ends_at)})
    return teacher_dict(teacher, sub)


def _normalize_phone(raw: str) -> str:
    digits = ''.join(c for c in clean_text(raw, 'phone') if c.isdigit())
    if len(digits) == 9:
        digits = '998' + digits
    if len(digits) != 12 or not digits.startswith('998'):
        raise ValidationError({'phone': _("Telefon raqami +998XXXXXXXXX ko'rinishida bo'lishi kerak.")})
    return '+' + digits


def _username_for(name: str) -> str:
    import re
    base = re.sub(r'[^a-z0-9]', '', name.lower().replace("'", '').replace('‘', '').replace('ʻ', ''))[:12] or 'teacher'
    for _try in range(30):
        candidate = f'{base}{secrets.randbelow(900) + 100}'
        if not User.objects.filter(username__iexact=candidate).exists():
            return candidate
    return f'{base}{secrets.token_hex(3)}'


@transaction.atomic
def create_demo_teacher(*, data: dict) -> tuple:
    """Demo o'qituvchi yaratadi. Qaytaradi: (PlanTeacher dict, login, parol) — parol faqat SMS uchun, javobga kirmaydi."""
    name = data.get('name') if isinstance(data.get('name'), str) else ''
    subject = data.get('subject') if isinstance(data.get('subject'), str) else ''
    name, subject = clean_text(name, 'name'), clean_text(subject, 'subject')
    if len(name) < 3:
        raise ValidationError({'name': _("Kamida 3 belgi.")})
    if len(subject) < 2:
        raise ValidationError({'subject': _("Kamida 2 belgi.")})
    if len(subject) > 100:
        raise ValidationError({'subject': _("Ko'pi bilan 100 belgi.")})
    phone = _normalize_phone(data.get('phone'))
    trial_days = data.get('trialDays')
    if isinstance(trial_days, bool) or not isinstance(trial_days, int) or not 1 <= trial_days <= 90:
        raise ValidationError({'trialDays': _("1 dan 90 gacha butun son bo'lishi kerak.")})
    source = data.get('source') if isinstance(data.get('source'), str) and data.get('source') in SOURCES else 'other'
    if User.objects.filter(phone=phone).exists():
        raise Conflict(_('Bu telefon raqami band.'))
    first, _sep, last = name.partition(' ')
    if max(len(first), len(last)) > 150:
        raise ValidationError({'name': _("Ism yoki familiya juda uzun (ko'pi bilan 150 belgi).")})
    password = ''.join(secrets.choice(string.ascii_letters + string.digits) for _i in range(10))
    username = _username_for(first)
    teacher = User.objects.create_user(
        username=username, password=password, role=User.Role.TEACHER, first_name=first, last_name=last.strip(), phone=phone,
        subject=subject, is_approved=True, must_change_password=True,
    )
    plans = plans_by_key()
    start = today()
    sub = TeacherSubscription.objects.create(
        teacher=teacher, plan=plans['demo'], source=source, joined_at=start, trial_started_at=start,
        trial_ends_at=start + timedelta(days=trial_days),
    )
    return teacher_dict(teacher, sub), username, password


# ── Snapshot va umumiy ko'rinish ─────────────────────────────────────────────

def mrr_of(subs: dict) -> int:
    return sum(s.plan.price_monthly for s in subs.values() if s.plan.key != 'demo' and s.paid_until and s.paid_until >= today())


def take_snapshot(subs=None, metrics=None) -> PlanSnapshot:
    subs = subs or ensure_all_subscriptions()
    metrics = metrics or teacher_metrics()
    approved = set(teachers_qs().values_list('pk', flat=True))
    snap, _created = PlanSnapshot.objects.update_or_create(date=today(), defaults={
        'teachers_total': len(approved), 'mrr': mrr_of({k: v for k, v in subs.items() if k in approved}),
        'students': sum(metrics[t]['students'] for t in approved), 'hours_total': int(sum(metrics[t]['minutes'] for t in approved) / 60),
    })
    return snap


def _month_ago_snapshot():
    """~bir oy oldingi snapshot (28 kundan eski eng yangisi); yo'q bo'lsa None (farq 0)."""
    return PlanSnapshot.objects.filter(date__lte=today() - timedelta(days=28)).order_by('-date').first()


def plans_overview() -> dict:
    subs_all = ensure_all_subscriptions()
    teachers = {t.pk: t for t in teachers_qs()}
    subs = {k: subs_all[k] for k in teachers}
    metrics = teacher_metrics()
    snap_now = take_snapshot(subs_all, metrics)
    old = _month_ago_snapshot()
    plans = all_plan_dicts(subs, metrics)
    students = sum(metrics[t]['students'] for t in teachers)
    capacity_total = sum(s.plan.max_students for s in subs.values() if s.plan.max_students)
    capacity_used = sum(metrics[t]['students'] for t, s in subs.items() if s.plan.max_students)
    month_start = timezone.now() - timedelta(days=30)
    recent_minutes = Lesson.objects.filter(status=Lesson.Status.FINISHED, starts_at__gte=month_start, course__teacher_id__in=teachers).aggregate(
        m=Sum('duration_min'))['m'] or 0
    top = sorted((t for t in teachers if subs[t].plan.key != 'demo'), key=lambda t: -metrics[t]['minutes'])[:3]
    return {
        'plans': plans,
        'summary': {
            'teachersTotal': len(teachers), 'teachersDelta': snap_now.teachers_total - old.teachers_total if old else 0,
            'activeStudents': students, 'capacityUsage': round(capacity_used / capacity_total * 100) if capacity_total else 0,
            'hoursTotal': int(sum(metrics[t]['minutes'] for t in teachers) / 60), 'hoursPerMonth': int(recent_minutes / 60),
            'mrr': snap_now.mrr, 'mrrDelta': snap_now.mrr - old.mrr if old else 0,
        },
        'attention': attention_items(teachers, subs, metrics),
        'topTeachers': [{'id': str(t), 'name': full_name(teachers[t]), 'planId': subs[t].plan.key, 'groups': metrics[t]['groups'],
                         'students': metrics[t]['students'], 'hoursTaught': hours(metrics[t]['minutes'])} for t in top],
    }


def update_plans(payload, *, admin: User | None = None, request=None) -> None:
    if not isinstance(payload, dict):
        raise ValidationError({'detail': _("Obyekt bo'lishi kerak.")})
    plans = plans_by_key()
    changes = []
    for key, data in payload.items():
        if key not in plans:
            raise ValidationError({key: _("Noma'lum tarif.")})
        data = data if isinstance(data, dict) else {}
        plan = plans[key]
        price = data.get('priceMonthly')
        if isinstance(price, bool) or not isinstance(price, int) or not 0 <= price <= 99999:
            raise ValidationError({f'{key}.priceMonthly': _("0 dan 99999 gacha butun son.")})
        trial = data.get('trialDays')
        if key == 'demo':
            if isinstance(trial, bool) or not isinstance(trial, int) or not 1 <= trial <= 365:
                raise ValidationError({f'{key}.trialDays': _("1 dan 365 gacha butun son bo'lishi kerak.")})
        elif trial is not None:
            raise ValidationError({f'{key}.trialDays': _("Faqat demo uchun; boshqalarda null.")})
        limits = data.get('limits')
        if limits is not None and not isinstance(limits, dict):
            raise ValidationError({f'{key}.limits': _("Obyekt bo'lishi kerak.")})
        limits = limits or {}
        values = {}
        for src, field in (('maxStudents', 'max_students'), ('maxGroups', 'max_groups'), ('groupSize', 'group_size')):
            if src not in limits:  # yuborilmagan limit o'zgarmaydi (avval null bo'lib o'chib ketardi)
                continue
            v = limits.get(src)
            if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= MAX_LIMIT):
                raise ValidationError({f'{key}.limits.{src}': _("1 dan 1000000 gacha butun son yoki null.")})
            values[field] = v
        changes.append((plan, price, trial, values))
    changed = {}
    with transaction.atomic():
        for plan, price, trial, values in changes:
            values = {'price_monthly': price, 'trial_days': trial, **values}
            diff = {field: [getattr(plan, field), v] for field, v in values.items() if getattr(plan, field) != v}
            if diff:
                changed[plan.key] = diff
            for field, v in values.items():
                setattr(plan, field, v)
            plan.save()
        if changed:  # narx va chegaralarni kim, qachon, nimadan nimaga o'zgartirgani
            audit.record(action='plan.update', actor=admin, meta=changed, request=request)


def plan_teachers(plan_key: str) -> list:
    if plan_key not in PLAN_ORDER:
        raise NotFound(_('Tarif topilmadi.'))
    subs = ensure_all_subscriptions()
    teachers = {t.pk: t for t in teachers_qs()}
    metrics = teacher_metrics()
    rows = [plan_teacher(teachers[k], s, metrics) for k, s in subs.items() if k in teachers and s.plan.key == plan_key]
    return sorted(rows, key=lambda r: -r['hoursTaught'])


def teacher_payments(teacher_id) -> list:
    """O'qituvchining to'lov tarixi (yangisi birinchi). Haqiqiy to'lov tizimi yo'q: bu admin "tarifga o'tkazdi/uzaytirdi" jurnali."""
    teacher = get_teacher(teacher_id)
    rows = PlanPayment.objects.filter(teacher=teacher).select_related('plan').order_by('-created_at')[:200]
    return [{'id': str(p.pk), 'planId': p.plan.key, 'amount': p.amount, 'months': p.months, 'paidAt': iso(p.created_at), 'kind': p.kind} for p in rows]


def teacher_detail(teacher_id) -> dict:
    teacher = get_teacher(teacher_id)
    sub = ensure_subscription(teacher)
    metrics = teacher_metrics()
    m = metrics[teacher.pk]
    plans = plans_by_key()
    subs = list(TeacherSubscription.objects.filter(plan=sub.plan).select_related('plan'))
    plan = plan_dict(sub.plan, subs, metrics)
    demo = sub.plan.key == 'demo'
    capacity = sub.plan.group_size
    # hamma guruhning sonlari yig'ma so'rovlar bilan (har guruhga to'rttadan so'rov o'rniga)
    courses = list(Course.objects.filter(teacher=teacher).order_by('-created_at'))
    finished = {
        row['course_id']: row for row in Lesson.objects.filter(course__in=courses, status=Lesson.Status.FINISHED)
        .order_by().values('course_id').annotate(n=Count('id'), minutes=Sum('duration_min'), last=Max('starts_at'))
    }
    members = dict(
        Enrollment.objects.filter(course__in=courses, status=Enrollment.Status.APPROVED)
        .order_by().values_list('course_id').annotate(n=Count('id'))
    )
    recent = _recent_starts(courses)
    groups = []
    for course in courses:
        agg = finished.get(course.pk, {})
        groups.append({
            'id': str(course.pk), 'name': course.title, 'schedule': _schedule_text(recent.get(course.pk, [])),
            'students': members.get(course.pk, 0), 'capacity': capacity,
            'hoursTaught': hours(agg.get('minutes')), 'lessonsCount': agg.get('n') or 0, 'lastLessonAt': iso(agg.get('last')),
        })
    lessons = []
    attendance_ratio = None
    if demo:
        start = sub.trial_started_at or sub.joined_at
        qs = with_attendance(Lesson.objects.filter(
            course__teacher=teacher, status=Lesson.Status.FINISHED, starts_at__date__gte=start,
        ).select_related('course')).order_by('-starts_at')[:20]
        attended_total = enrolled_total = 0
        for lesson in qs:
            attended_total, enrolled_total = attended_total + lesson.attended, enrolled_total + lesson.enrolled
            lessons.append({'id': str(lesson.pk), 'title': lesson.title or lesson.course.title, 'startsAt': iso(lesson.starts_at),
                            'durationMinutes': lesson.duration_min, 'attended': lesson.attended, 'enrolled': lesson.enrolled})
        attendance_ratio = attended_total / enrolled_total if enrolled_total else None
    trial = None
    if demo and sub.trial_started_at and sub.trial_ends_at:
        total = (sub.trial_ends_at - sub.trial_started_at).days
        left = (sub.trial_ends_at - today()).days
        trial = {'startedAt': day(sub.trial_started_at), 'endsAt': day(sub.trial_ends_at), 'totalDays': total,
                 'usedDays': max(0, min(total, total - left)), 'daysLeft': left}
    subscription = None
    if not demo:
        subscription = {'activatedAt': day(sub.activated_at), 'paidUntil': day(sub.paid_until),
                        'daysLeft': (sub.paid_until - today()).days if sub.paid_until else 0,
                        'monthsPaid': sub.months_paid, 'totalPaid': sub.total_paid}
    activity = None
    if demo and attendance_ratio is not None:
        activity = 'high' if attendance_ratio >= 0.85 else 'medium' if attendance_ratio >= 0.6 else 'low'
    return {
        'teacher': plan_teacher(teacher, sub, metrics), 'plan': plan, 'joinedAt': day(sub.joined_at), 'source': sub.source, 'groups': groups,
        'recentLessons': lessons, 'trial': trial, 'subscription': subscription,
        'recommendedPlanId': recommended_plan(m['students'], m['groups'], plans) if demo else None, 'activity': activity,
    }


_WEEKDAYS = ['Du', 'Se', 'Cho', 'Pa', 'Ju', 'Sha', 'Ya']


def _recent_starts(courses: list) -> dict:
    """{guruh_id: oxirgi 12 ta (bekor qilinmagan) darsning vaqti, yangisi birinchi} — hamma guruh uchun bitta so'rov."""
    rows = Lesson.objects.filter(course__in=courses).exclude(status=Lesson.Status.CANCELLED).annotate(
        position=Window(RowNumber(), partition_by=[F('course_id')], order_by=F('starts_at').desc()),
    ).filter(position__lte=12).values_list('course_id', 'starts_at')
    recent: dict = {}
    for course_id, starts_at in rows:
        recent.setdefault(course_id, []).append(starts_at)
    return {course_id: sorted(starts, reverse=True) for course_id, starts in recent.items()}


def _schedule_text(starts: list) -> str:
    """"Du, Cho — 18:00": shu guruhning yaqin/oxirgi darslari hafta kunlari va vaqti bo'yicha."""
    if not starts:
        return ''
    local = [timezone.localtime(moment) for moment in starts]
    days = sorted({d.weekday() for d in local})
    clock = local[0].strftime('%H:%M')
    return f'{", ".join(_WEEKDAYS[d] for d in days)} — {clock}'
