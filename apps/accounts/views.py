"""Accounts views — yupqa qatlam: HTTP <-> service/selector.

Biznes-logika services.py da, ko'rish huquqi selectors.py da, ruxsatlar
apps.core.permissions registry'sida.
"""
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import generics, serializers, status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.core import audit
from apps.core.permissions import RequirePerm
from apps.core.text import clean_text

from . import selectors, services, sessions
from .models import User, UserSession
from .realtime import SHOWN_FIELDS, announce_user_updated
from .serializers import (
    AdminCertificateSerializer,
    CertificateSerializer,
    ChildCreateSerializer,
    ConsentSerializer,
    ContactUserSerializer,
    LinkedAccountSerializer,
    LinkRequestSerializer,
    LinkRespondSerializer,
    LinkSerializer,
    MeSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PasswordResetVerifySerializer,
    RegisterSerializer,
)


class RegisterView(APIView):
    """Ochiq ro'yxatdan o'tish — muvaffaqiyatli bo'lsa darhol token ham
    qaytadi (auto-login): parol shu so'rovning o'zida tasdiqlangan, alohida
    `/login/` chaqirish shart emas — bir xil telefon raqami bilan ikkinchi
    rol-akkaunt ochayotganda ham qurilma darhol "eslab qoladi"."""

    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.register_user(
            request=request, require_email=settings.REGISTER_REQUIRES_EMAIL, **serializer.validated_data,
        )
        refresh = sessions.issue_refresh(user, request)
        services.record_login(user=user, request=request, session_id=refresh.get('sid'))
        return Response({
            **RegisterSerializer(user).data,
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        }, status=status.HTTP_201_CREATED)


class SocialLoginView(APIView):
    """Google / Apple bilan kirish yoki ro'yxatdan o'tish: `POST /auth/social/<google|apple>/`.

    Tana: `{id_token, role?, first_name?, last_name?}` (Apple ismni faqat birinchi marta mijozga beradi — mijoz uni
    `first_name`/`last_name` da yuborsin). Javob:
    - `200 {access, refresh}` — mavjud akkauntga kirdi;
    - `200 {two_factor_required, challenge_token, ...}` — akkauntda 2FA yoqilgan (odatiy loginniki bilan bir xil);
    - `201 {...user, access, refresh}` — yangi akkaunt ochildi (`role` berilganda);
    - `200 {signup_required: true, email, first_name, last_name}` — yangi foydalanuvchi: rol tanlatib qayta yuboring."""

    permission_classes = [AllowAny]
    throttle_scope = 'login'
    # Faqat 'login' chegarasi: umumiy AnonRateThrottle (60/min, bitta IP) bu yo'llarga qo'llanmasin — maktab Wi-Fi'sida
    # bir IP ostida ko'p o'quvchi kiradi / tokenini yangilaydi (yuk sinovi 2026-11-01: 250 loginning 190 tasi 429 olgan).
    throttle_classes = [ScopedRateThrottle]

    def post(self, request, provider):
        from .social import APPLE, GOOGLE

        if provider not in (GOOGLE, APPLE):
            raise NotFound()
        role = request.data.get('role') or None
        if role is not None and role not in (User.Role.TEACHER, User.Role.PARENT, User.Role.STUDENT):
            raise ValidationError({'role': _("Faqat o'qituvchi, ota-ona yoki o'quvchi ro'yxatdan o'ta oladi.")})
        state, value = services.social_login(
            provider=provider, id_token=request.data.get('id_token'), role=role,
            first_name=clean_text(request.data.get('first_name'), 'first_name'), last_name=clean_text(request.data.get('last_name'), 'last_name'),
            request=request,
        )
        if state == 'signup_required':
            return Response({
                'signup_required': True, 'email': value.email, 'first_name': value.first_name, 'last_name': value.last_name,
            })
        user = value
        if state == 'login' and user.two_factor_enabled:
            return Response(services.two_factor_challenge(user))
        refresh = sessions.issue_refresh(user, request)
        services.record_login(user=user, request=request, session_id=refresh.get('sid'))
        tokens = {'access': str(refresh.access_token), 'refresh': str(refresh)}
        if state == 'created':
            return Response({**RegisterSerializer(user).data, **tokens}, status=status.HTTP_201_CREATED)
        return Response(tokens)


class RegisterPhoneRequestView(APIView):
    """`{phone}` -> SMS kod (ro'yxatdan o'tishdan oldin): `{sent, expires_in, retry_after}`."""

    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.register_phone_request(phone=request.data.get('phone')))


class RegisterPhoneVerifyView(APIView):
    """`{phone, code}` -> `{phone_token}`; tokenni `/auth/register/` ga yuboring."""

    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.register_phone_verify(phone=request.data.get('phone'), code=request.data.get('code')))


class RegisterOptionsView(APIView):
    """`GET /auth/register/options/` — ro'yxatdan o'tish oynasi nimalarni ko'rsatishi kerak: `email_required` (tasdiqlangan email
    majburiy), `email_available` / `phone_available` (kod yuboradigan xizmat ulanganmi)."""

    permission_classes = [AllowAny]

    def get(self, request):
        from apps.core import mailer, sms

        return Response({
            'email_required': settings.REGISTER_REQUIRES_EMAIL,
            'email_available': mailer.configured(),
            'phone_available': sms.configured(),
        })


class RegisterEmailRequestView(APIView):
    """`{email}` -> emailga kod (ro'yxatdan o'tishdan oldin): `{sent, expires_in, retry_after}`."""

    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.register_email_request(email=request.data.get('email')))


class RegisterEmailVerifyView(APIView):
    """`{email, code}` -> `{email_token, expires_in}`; tokenni va emailni `/auth/register/` ga yuboring."""

    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.register_email_verify(email=request.data.get('email'), code=request.data.get('code')))


class MeEmailRequestView(APIView):
    """`{email}` -> YANGI manzilga kod (email qo'shish yoki o'zgartirish)."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.email_change_request(
            user=request.user, email=request.data.get('email'), password=request.data.get('password'),
        ))


class MeEmailConfirmView(APIView):
    """`{email, code}` -> email almashtiriladi va tasdiqlangan bo'ladi; yangilangan profil qaytadi."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        user = services.email_change_confirm(
            user=request.user, email=request.data.get('email'), code=request.data.get('code'), request=request,
        )
        return Response(MeSerializer(user, context={'request': request}).data)


class MePhoneRequestView(APIView):
    """`{phone}` -> yangi raqamga kod yuboriladi."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.phone_change_request(
            user=request.user, phone=request.data.get('phone'), password=request.data.get('password'),
        ))


class MePhoneConfirmView(APIView):
    """`{phone, code}` -> raqam almashtiriladi va tasdiqlangan bo'ladi; yangilangan profil qaytadi."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        user = services.phone_change_confirm(
            user=request.user, phone=request.data.get('phone'), code=request.data.get('code'), request=request,
        )
        return Response(MeSerializer(user, context={'request': request}).data)


class MeAvatarView(APIView):
    """Profil rasmi, hamma rol uchun: `POST`/`PUT` multipart `avatar` (yoki `image`) — yuklash, javob `auth/me/` bilan bir xil;
    `DELETE` — o'chirish (fayl ham)."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        picture = request.FILES.get('avatar') or request.FILES.get('image')
        if picture is None:
            raise ValidationError({'avatar': _('Rasm fayli kerak.')})
        serializer = MeSerializer(request.user, data={'avatar': picture}, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        announce_user_updated(serializer.save(), request)
        return Response(serializer.data)

    put = post

    def delete(self, request):
        user = request.user
        if user.avatar:
            user.avatar.delete(save=False)
            user.avatar = None
            user.save(update_fields=['avatar'])
            announce_user_updated(user, request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# Brute-force himoyasi: umumiy 'auth' chegarasi IP bo'yicha va yuqori (maktab Wi-Fi'sida bir IP ostida ko'p o'quvchi kirishi uchun),
# shuning uchun har bir (IP + login) juftligi uchun muvaffaqiyatsiz urinishlar alohida sanaladi.
LOGIN_FAIL_LIMIT = 10
LOGIN_FAIL_WINDOW = 600  # soniya
# Hisob bo'yicha (IP dan qat'i nazar): IP almashtirib bitta akkauntga cheksiz parol sinab bo'lmasin (2026-12-06 audit)
ACCOUNT_FAIL_LIMIT = 20
ACCOUNT_FAIL_WINDOW = 900


def _login_fail_key(request) -> str:
    data = request.data if hasattr(request.data, 'get') else {}
    username = services.canonical_login(str(data.get('username', '')).strip()[:150])
    return f'login_fail:{BaseThrottle().get_ident(request)}:{username}'


def _account_fail_key(request) -> str:
    data = request.data if hasattr(request.data, 'get') else {}
    return f'login_fail_acct:{services.canonical_login(str(data.get("username", "")).strip()[:150])}'


class LoginView(TokenObtainPairView):
    throttle_scope = 'login'
    # Faqat 'login' chegarasi: umumiy AnonRateThrottle (60/min, bitta IP) bu yo'llarga qo'llanmasin — maktab Wi-Fi'sida
    # bir IP ostida ko'p o'quvchi kiradi / tokenini yangilaydi (yuk sinovi 2026-11-01: 250 loginning 190 tasi 429 olgan).
    throttle_classes = [ScopedRateThrottle]
    serializer_class = sessions.SessionTokenObtainPairSerializer

    @staticmethod
    def _count_failure(fail_key, window=LOGIN_FAIL_WINDOW):
        cache.add(fail_key, 0, window)
        try:
            cache.incr(fail_key)
        except ValueError:
            cache.set(fail_key, 1, window)

    def _count_failures(self, fail_key, account_key):
        self._count_failure(fail_key)
        self._count_failure(account_key, ACCOUNT_FAIL_WINDOW)

    def post(self, request, *args, **kwargs):
        fail_key = _login_fail_key(request)
        account_key = _account_fail_key(request)
        if cache.get(fail_key, 0) >= LOGIN_FAIL_LIMIT or cache.get(account_key, 0) >= ACCOUNT_FAIL_LIMIT:
            return Response(
                {'detail': _("Juda ko'p muvaffaqiyatsiz urinish. Bir necha daqiqadan keyin qayta urinib ko'ring.")},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        try:
            response = super().post(request, *args, **kwargs)
        except APIException as exc:  # noto'g'ri login/parol shu yerda istisno bo'lib chiqadi (DRF uni keyin javobga aylantiradi)
            if exc.status_code in (status.HTTP_400_BAD_REQUEST, status.HTTP_401_UNAUTHORIZED):
                self._count_failures(fail_key, account_key)
            raise
        if response.status_code in (status.HTTP_400_BAD_REQUEST, status.HTTP_401_UNAUTHORIZED):
            self._count_failures(fail_key, account_key)
        elif response.status_code == status.HTTP_200_OK:
            cache.delete_many([fail_key, account_key])
        if response.status_code != 200 or 'access' not in response.data:
            return response  # 2FA yoqilgan bo'lsa bu yerda hali token yo'q — `two_factor_required`

        from .models import User

        # Muvaffaqiyatli login — IP/qurilma jurnaliga yoziladi (auth.login)
        try:  # login yoki email bilan kirilgan bo'lishi mumkin — foydalanuvchini yozilgan tokendan olamiz
            from rest_framework_simplejwt.tokens import AccessToken

            user = User.objects.filter(pk=AccessToken(response.data['access'])['user_id']).first()
        except Exception:  # noqa: BLE001
            user = None
        if user is not None:
            try:
                from rest_framework_simplejwt.tokens import RefreshToken

                session_id = RefreshToken(response.data['refresh']).get('sid')
            except Exception:  # noqa: BLE001 — seans id'si bo'lmasa ham kirish yozilaveradi
                session_id = None
            services.record_login(user=user, request=request, session_id=session_id)
        return response


class LoginHistoryView(APIView):
    """Login tarixi: o'ziniki; ota-ona `?student=<id>` bilan bolasiniki.

    Har yozuvda: vaqt, IP, qurilma (User-Agent) va o'zgarish bayroqlari
    (new_ip / new_device) — "boshqa joydan kirildi" darhol ko'rinadi.

    `?group=device` — har kirish emas, har QURILMA bitta qator: `device`, `last_login_at`, `last_seen_at` (qurilma
    oxirgi marta ishlatilgan payt), `login_count`, `last_ip`,
    `location`, `session_active`, `is_current` (qurilmalar soni = `count` yoki massiv uzunligi).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from apps.lessons.filters import parse_bound  # sana yoki ISO sana-vaqt

        params = request.query_params
        device = params.get('device')
        if device and device not in ('phone', 'tablet', 'computer'):
            raise ValidationError({'device': _("phone, tablet yoki computer bo'lishi kerak.")})
        group = params.get('group')
        if group and group != 'device':
            raise ValidationError({'group': _("Faqat group=device qo'llab-quvvatlanadi.")})
        build = services.login_devices if group == 'device' else services.login_history
        extra = {} if group == 'device' else {'limit': 500}
        rows = build(
            viewer=request.user, student_id=params.get('student'), request=request,
            date_from=parse_bound(params.get('from'), end=False), date_to=parse_bound(params.get('to'), end=True), device_type=device,
            **extra,
        )
        if 'page' not in params and 'page_size' not in params:
            return Response(rows[:50])  # eski mijozlar uchun oddiy massiv
        try:
            size = max(1, min(int(params.get('page_size', 10)), 100))
            page = max(1, int(params.get('page', 1)))
        except ValueError:
            raise ValidationError({'page': _("Sahifa raqami son bo'lishi kerak.")}) from None
        start = (page - 1) * size

        def page_link(number):
            query = params.copy()  # from/to/device/student va boshqa filtrlar saqlanadi
            query['page'], query['page_size'] = str(number), str(size)
            return request.build_absolute_uri(f'{request.path}?{query.urlencode()}')

        return Response({
            'count': len(rows),
            'next': page_link(page + 1) if start + size < len(rows) else None,
            'previous': page_link(page - 1) if page > 1 else None,
            'results': rows[start:start + size],
        })


class RefreshView(TokenRefreshView):
    throttle_scope = 'login'
    # Faqat 'login' chegarasi: umumiy AnonRateThrottle (60/min, bitta IP) bu yo'llarga qo'llanmasin — maktab Wi-Fi'sida
    # bir IP ostida ko'p o'quvchi kiradi / tokenini yangilaydi (yuk sinovi 2026-11-01: 250 loginning 190 tasi 429 olgan).
    throttle_classes = [ScopedRateThrottle]
    serializer_class = sessions.SessionTokenRefreshSerializer

    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except ObjectDoesNotExist:
            # Token egasi o'chirilgan: simplejwt buni 500 qiladi — frontend sessiyani tugatishi uchun 401 qaytaramiz
            raise InvalidToken(_('Foydalanuvchi topilmadi.'))


class LogoutView(APIView):
    """Chiqish — berilgan refresh token bekor qilinadi (blacklist), qayta
    ishlatib bo'lmaydi. Boshqa qurilmalardagi sessiyalarga ta'sir qilmaydi."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        services.logout(
            user=request.user,
            refresh_token=request.data.get('refresh'),
            device_id=request.data.get('device_id'),
            sid=(request.auth.get('sid') if getattr(request, 'auth', None) is not None and hasattr(request.auth, 'get') else None),
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    """O'z profilim — javobda `linked_accounts` ham bor (xuddi shu telefon
    raqamidagi boshqa rol-akkauntlar, agar bo'lsa)."""

    permission_classes = [IsAuthenticated]
    serializer_class = MeSerializer

    def get_object(self):
        return self.request.user

    def perform_update(self, serializer):
        shown = SHOWN_FIELDS & set(serializer.validated_data)  # boshqalarning ekranida ko'rinadigan maydonlar
        user = serializer.save()
        if shown:
            announce_user_updated(user, self.request)

    def delete(self, request, *args, **kwargs):
        """Akkauntni o'chirish = faolsizlantirish (ma'lumot saqlanadi, kirib bo'lmaydi). Ixtiyoriy `{"password": "..."}`
        berilsa — tekshiriladi."""
        services.deactivate_account(user=request.user, password=request.data.get('password'), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionListView(APIView):
    """Seanslar (qurilmalar): `[{id, device, ip, city, last_active, is_current, active, revoked_at}]` (`city` — GEOIP_CITY_DB
    sozlangan bo'lsa, aks holda null). Avval faollari, keyin oxirgi 30 kunda yopilganlari (`active: false`) — "hammasidan
    chiqarish"dan keyin qurilmalar ro'yxatdan yo'qolmay "faol emas" bo'lib turadi (2026-12-18)."""

    permission_classes = [IsAuthenticated]
    ENDED_DAYS = 30
    ENDED_LIMIT = 30

    def get(self, request):
        current = str((request.auth or {}).get('sid') or '')
        active = list(UserSession.objects.filter(user=request.user, revoked_at__isnull=True))
        ended = list(
            UserSession.objects.filter(
                user=request.user, revoked_at__gte=timezone.now() - timedelta(days=self.ENDED_DAYS),
            ).order_by('-revoked_at')[: self.ENDED_LIMIT]
        )
        return Response([{
            'id': str(s.id), 'device': s.device, 'ip': s.ip, 'city': s.city or None,
            'last_active': s.last_active, 'is_current': s.revoked_at is None and str(s.id) == current,
            'active': s.revoked_at is None, 'revoked_at': s.revoked_at,
        } for s in active + ended])


class SessionDetailView(APIView):
    """Bitta seansdan chiqarish (o'zingiznikidan ham bo'ladi — bu "chiqish" bilan teng)."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        session = UserSession.objects.filter(pk=pk, user=request.user, revoked_at__isnull=True).first()
        if session is None:
            raise NotFound(_('Seans topilmadi.'))
        sessions.revoke(session)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionLogoutOthersView(APIView):
    """Joriy qurilmadan tashqari hamma seanslardan chiqarish. Joriy seans token ichidagi `sid`dan aniqlanadi — eski
    (yangilanmagan) tokenda u yo'q, shunda avval qayta kirish/yangilash kerak (400)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        current = (request.auth or {}).get('sid')
        if not current:
            raise ValidationError({'detail': _('Joriy seans aniqlanmadi — qayta kiring.')})
        count = services.end_other_sessions(request.user, request=request)
        services.detach_foreign_links([request.user], request=request)  # "begona qurilmalarni chiqarish" — begona bog'lanishlar ham
        return Response({'revoked': count})


class MeStatsView(APIView):
    """Profil ko'rsatkichlari: `{groups, students, experience_years}`."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(services.me_stats(request.user))


class PasswordChangeView(APIView):
    """Joriy parolni tekshirib yangisini qo'yadi. Javob: `{password_changed_at}`."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        changed_at = services.change_password(
            user=request.user, request=request, **serializer.validated_data,
        )
        # /auth/me/ dagi bilan bir xil ko'rinishda (vaqt mintaqasi)
        return Response({'password_changed_at': serializers.DateTimeField().to_representation(changed_at)})


class PasswordResetRequestView(APIView):
    """Parolni tiklash, 1-qadam: `{phone}` -> SMS kod YOKI `{email}` -> tasdiqlangan emailga kod. Javob `{sent, expires_in, retry_after}`.
    Telefon: raqam topilmasa 404. Email: topilmasa ham xuddi shunday javob (manzil oshkor bo'lmasin). Juda tez qayta so'ralsa 429
    (`retry_after`); SMS/email xizmati ulanmagan bo'lsa 503."""

    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(services.password_reset_request(request=request, **serializer.validated_data))


class PasswordResetVerifyView(APIView):
    """2-qadam: `{phone, code}` yoki `{email, code}` -> `{reset_token, expires_in}` (bir martalik token)."""

    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = PasswordResetVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(services.password_reset_verify(**serializer.validated_data))


class PasswordResetConfirmView(APIView):
    """3-qadam: `{reset_token, password}` -> `{ok: true}`. Shu telefondagi akkauntlar paroli yangilanadi, hamma seans yopiladi."""

    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(services.password_reset_confirm(request=request, **serializer.validated_data))


class SendCodeView(APIView):
    """Tasdiqlash kodi yuborish. `channel`: `email` yoki `phone` (SMS)."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'
    channel = 'email'

    def post(self, request):
        send = services.send_email_code if self.channel == 'email' else services.send_phone_code
        return Response(send(user=request.user))


class VerifyCodeView(APIView):
    """`{code}` -> `{verified: true}` (email yoki telefon tasdiqlandi)."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'
    channel = 'email'

    def post(self, request):
        verify = services.verify_email if self.channel == 'email' else services.verify_phone
        return Response(verify(user=request.user, code=request.data.get('code'), request=request))


class TwoFactorView(APIView):
    """`GET /auth/2fa/` -> `{enabled}`."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'enabled': request.user.two_factor_enabled})


class TwoFactorEnableView(APIView):
    """`{password}` -> SMS kod yuboriladi (`{sent, expires_in, retry_after}`)."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.two_factor_enable(user=request.user, password=request.data.get('password')))


class TwoFactorConfirmView(APIView):
    """`{code}` -> `{enabled: true}`."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.two_factor_confirm(user=request.user, code=request.data.get('code'), request=request))


class TwoFactorDisableView(APIView):
    """`{password}` -> `{enabled: false}`."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        return Response(services.two_factor_disable(user=request.user, password=request.data.get('password'), request=request))


class TwoFactorLoginView(APIView):
    """Loginning 2-bosqichi: `{challenge_token, code}` -> `{access, refresh}` (odatiy login javobi bilan bir xil)."""

    permission_classes = [AllowAny]
    throttle_scope = 'login'
    # Faqat 'login' chegarasi: umumiy AnonRateThrottle (60/min, bitta IP) bu yo'llarga qo'llanmasin — maktab Wi-Fi'sida
    # bir IP ostida ko'p o'quvchi kiradi / tokenini yangilaydi (yuk sinovi 2026-11-01: 250 loginning 190 tasi 429 olgan).
    throttle_classes = [ScopedRateThrottle]

    def post(self, request):
        user = services.two_factor_login(
            challenge_token=request.data.get('challenge_token') or '', code=request.data.get('code'), request=request,
        )
        refresh = sessions.issue_refresh(user, request)
        services.record_login(user=user, request=request, session_id=refresh.get('sid'))
        return Response({'access': str(refresh.access_token), 'refresh': str(refresh)})


class SwitchAccountView(APIView):
    """ANIQ bog'langan boshqa rol-akkauntga parolsiz o'tish
    (`linked_accounts` — /auth/me/ javobida ko'rinadi; telefon raqami bir xil bo'lishi yetarli EMAS). Joriy access token
    yetarli; yangi juft token (access+refresh) maqsad akkaunt uchun qaytadi."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request, pk):
        target = services.switch_account(current_user=request.user, target_id=pk, request=request)
        if target.two_factor_enabled:  # 2FA li akkaunt: SMS kod, so'ng `/auth/2fa/login/` (login bilan bir xil)
            return Response(services.two_factor_challenge(target))
        refresh = sessions.issue_refresh(target, request)
        return Response({
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': MeSerializer(target).data,
        })


class SwitchRoleView(APIView):
    """Boshqa rolga parolsiz o'tish — bog'langan akkaunt bo'lsa shunga, hech qayerda yo'q bo'lsa avtomatik
    yaratilib bog'lanadi. Shu telefon raqamida o'sha rol bog'lanmagan holda bor bo'lsa — `409 account_exists`.
    Faqat o'zi o'quvchi bo'lib kirganlar bajara olmaydi (`services.switch_or_provision_role`)."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        role = clean_text(request.data.get('role'), 'role')
        target = services.switch_or_provision_role(current_user=request.user, role=role, request=request)
        if target.two_factor_enabled:
            return Response(services.two_factor_challenge(target))
        refresh = sessions.issue_refresh(target, request)
        return Response({
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': MeSerializer(target).data,
        })


class AccountLinkView(APIView):
    """Boshqa rol-akkauntni UNING PAROLINI kiritib joriy akkauntga bog'lash: `{username, password}`.
    Bog'langandan keyin ikkalasi bir-biriga parolsiz o'tadi (`/auth/switch/<id>/`)."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        target = services.link_account_with_password(
            current_user=request.user,
            username=request.data.get('username') or '',
            password=request.data.get('password') or '',
            request=request,
        )
        return Response({
            'account': {'id': str(target.pk), 'username': target.username, 'role': target.role},
            'linked_accounts': LinkedAccountSerializer(selectors.linked_accounts(request.user), many=True).data,
        }, status=status.HTTP_201_CREATED)


class AccountUnlinkView(APIView):
    """`DELETE /auth/account-links/<id>/` — bog'langan rol-akkauntni ajratish (endi parolsiz o'tib bo'lmaydi).
    Javob: qolgan `linked_accounts`."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        services.unlink_account(current_user=request.user, target_id=pk, request=request)
        return Response({'linked_accounts': LinkedAccountSerializer(selectors.linked_accounts(request.user), many=True).data})


class ChildCreateView(APIView):
    permission_classes = [RequirePerm('child.create')]

    def post(self, request):
        serializer = ChildCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        child = services.create_child(creator=request.user, request=request, **serializer.validated_data)
        data = ChildCreateSerializer(child).data
        if getattr(child, 'enrolled_course_id', None):
            data['course_id'] = str(child.enrolled_course_id)
        return Response(data, status=status.HTTP_201_CREATED)


class LinkListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LinkSerializer

    def get_queryset(self):
        return selectors.links_for_user(self.request.user)


class LinkRequestView(APIView):
    permission_classes = [RequirePerm('link.request')]

    def post(self, request):
        serializer = LinkRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        link, created = services.request_link(
            parent=request.user, username=data.get('username'),
            invite_code=data.get('invite_code'), request=request,
        )
        return Response(
            LinkSerializer(link).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class LinkRespondView(APIView):
    permission_classes = [RequirePerm('link.respond')]

    def post(self, request, pk):
        serializer = LinkRespondSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        link = services.respond_link(
            student=request.user, link_id=pk, action=serializer.validated_data['action'], request=request,
        )
        return Response(LinkSerializer(link).data)


class LinkCancelView(APIView):
    """POST /auth/links/<id>/cancel/ — ota-ona o'zi yuborgan, javob kutilayotgan so'rovni bekor qiladi (yozuv o'chadi)."""

    permission_classes = [RequirePerm('link.request')]

    def post(self, request, pk):
        services.cancel_link(parent=request.user, link_id=pk, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LinkRemindView(APIView):
    """POST /auth/links/<id>/remind/ — kutilayotgan so'rov bo'yicha o'quvchiga eslatma (sutkasiga 1 marta; oshsa 429 + `retry_after`)."""

    permission_classes = [RequirePerm('link.request')]

    def post(self, request, pk):
        link = services.remind_link(parent=request.user, link_id=pk, request=request)
        return Response(LinkSerializer(link, context={'request': request}).data)


class LinkUnlinkView(APIView):
    """POST /auth/links/<id>/unlink/ (yoki DELETE /auth/links/<id>/) — ota-ona tasdiqlangan bog'lanishni uzadi: bog'lanish va
    shu ota-ona bergan rozilik yozuvlari o'chadi, o'quvchiga xabar boradi."""

    permission_classes = [RequirePerm('link.request')]

    def post(self, request, pk):
        services.unlink_child(parent=request.user, link_id=pk, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    delete = post


class LinkDetailView(LinkUnlinkView):
    """`PATCH /auth/links/<id>/ {focus_alert_after}` — farzand darsdan necha marta chiqqanda xabar kelsin (1-20, standart 3).
    `DELETE` — bog'lanishni uzish (yuqoridagi bilan bir xil)."""

    def patch(self, request, pk):
        link = services.set_focus_alert_after(
            parent=request.user, link_id=pk, value=request.data.get('focus_alert_after'), request=request)
        return Response(LinkSerializer(link, context={'request': request}).data)


class UsernameAvailableView(APIView):
    """GET /auth/username-available/?username=... -> `{available, valid, suggestions: [...]}` (takliflar serverda bo'shligi
    tekshirilgan). Bola hisobini yaratishda yozish paytida tekshiruv uchun; faqat tizimga kirganlarga."""

    permission_classes = [IsAuthenticated]
    throttle_scope = 'lookup'

    def get(self, request):
        return Response(services.username_availability(request.query_params.get('username', '')))


class LoginRecognizeView(APIView):
    """POST /auth/logins/<id>/recognize/ — ota-ona "Bu farzandim" deydi: qurilma tanish deb belgilanadi."""

    permission_classes = [RequirePerm('link.view')]

    def post(self, request, pk):
        return Response(services.recognize_login(parent=request.user, login_id=pk, request=request))


class ChildSessionListView(APIView):
    """GET /auth/children/<student_id>/sessions/ — farzandning seanslari (ota-ona uchun)."""

    permission_classes = [RequirePerm('link.view')]

    def get(self, request, student_id):
        return Response(services.child_sessions(parent=request.user, student_id=student_id))


class ChildSessionDetailView(APIView):
    """DELETE /auth/children/<student_id>/sessions/<sid>/ — bitta seansni tugatish (farzandga xabar boradi)."""

    permission_classes = [RequirePerm('link.view')]

    def delete(self, request, student_id, sid):
        services.end_child_session(parent=request.user, student_id=student_id, session_id=sid, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChildSessionLogoutAllView(APIView):
    """POST /auth/children/<student_id>/sessions/logout-all/ — farzandning hamma seansini tugatish (farzandga xabar boradi)."""

    permission_classes = [RequirePerm('link.view')]

    def post(self, request, student_id):
        return Response({'ended': services.end_all_child_sessions(parent=request.user, student_id=student_id, request=request)})


class UserSearchView(APIView):
    """Admin: bildirishnoma yuborish uchun istalgan rol bo'yicha foydalanuvchi qidirish
    (lessons.CourseViewSet.search_students bilan bir xil naqsh, lekin barcha rollar)."""

    def get_permissions(self):
        if getattr(self.request.user, 'role', None) in ('teacher', 'student', 'parent'):
            # `@username` — butun platformadan, ism — faqat 1:1 suhbati borlar orasidan (apps.chat.contacts.people_search)
            return [RequirePerm('chat.use')()]
        return [RequirePerm('user.manage')()]

    def get(self, request):
        from django.db.models import Q

        from .models import User

        from apps.core.text import search_term

        q = search_term(request.query_params.get('q'))
        role = request.query_params.get('role') or None
        if role is not None and role not in ('teacher', 'student', 'parent'):
            raise ValidationError({'role': _("teacher, student yoki parent bo'lishi kerak.")})
        if len(q) < 2:
            return Response([])
        if request.user.role in ('teacher', 'student', 'parent'):
            from apps.chat import contacts

            # username — butun platformadan, ism — faqat 1:1 suhbati borlar orasidan; `@` ixtiyoriy
            return Response(contacts.people_search(request.user, q, role))
        users = User.objects.filter(
            Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
        ).exclude(pk=request.user.pk).order_by('username')
        users = (users.filter(role=role) if role else users)[:10]
        return Response(ContactUserSerializer(users, many=True).data)


class AdminTeacherSerializer(ContactUserSerializer):
    """Admin ro'yxati: o'qituvchi + test yaratish xizmati yoqilganmi."""

    class Meta(ContactUserSerializer.Meta):
        fields = ContactUserSerializer.Meta.fields + ['can_create_tests']
        read_only_fields = ContactUserSerializer.Meta.read_only_fields + ['can_create_tests']


class TeacherStatsListView(generics.ListAPIView):
    """Admin: barcha o'qituvchilar ro'yxati, har birining umumiy reytingi bilan (+ `can_create_tests`)."""

    permission_classes = [RequirePerm('user.manage')]
    serializer_class = AdminTeacherSerializer

    def get_queryset(self):
        return selectors.teacher_list()


class PendingTeachersListView(generics.ListAPIView):
    """Admin: tasdiq kutayotgan (hali faollashtirilmagan) o'qituvchilar."""

    permission_classes = [RequirePerm('user.manage')]
    serializer_class = ContactUserSerializer

    def get_queryset(self):
        return selectors.pending_teachers()


class TeacherVideoStatsView(APIView):
    """Admin: Storage — har bir o'qituvchida nechta tayyor dars-yozuvi
    (video) borligi + platformadagi jami video soni."""

    permission_classes = [RequirePerm('user.manage')]

    def get(self, request):
        from apps.lessons import selectors as lesson_selectors
        return Response(lesson_selectors.video_stats_by_teacher())


class ApproveTeacherView(APIView):
    """Admin: o'qituvchini tasdiqlash — shundan keyin kira oladi."""

    permission_classes = [RequirePerm('user.manage')]

    def post(self, request, pk):
        teacher = services.approve_teacher(admin=request.user, teacher_id=pk, request=request)
        return Response(ContactUserSerializer(teacher).data)


class TeacherStatsDetailView(APIView):
    """Admin: bitta o'qituvchi uchun to'liq statistika — reyting, kurslar/
    darslar/o'quvchilar soni, ishonchlilik va baholar taqsimoti (admin panel)."""

    permission_classes = [RequirePerm('user.manage')]

    def get(self, request, pk):
        teacher = services.get_teacher(teacher_id=pk)
        return Response(selectors.teacher_detail_stats(teacher))


class _RatingsWithSummaryMixin:
    """Sahifalangan baholar ro'yxatiga `summary` (BARCHA baholar bo'yicha, sahifadan mustaqil) qo'shiladi:
    `{average, count, distribution: {"5": n, "4": n, "3": n, "2": n, "1": n}}`."""

    def list(self, request, *args, **kwargs):
        from apps.lessons import selectors as lesson_selectors

        response = super().list(request, *args, **kwargs)
        if isinstance(response.data, dict):
            response.data['summary'] = lesson_selectors.rating_summary(self.get_queryset())
        return response


class TeacherRatingsListView(_RatingsWithSummaryMixin, generics.ListAPIView):
    """Admin: bitta o'qituvchining barcha darslariga qo'yilgan baholari
    (o'quvchi fikr-mulohazasi bilan) — o'quvchi tomonidan berilgan reytingni
    ko'rish uchun."""

    permission_classes = [RequirePerm('user.manage')]

    def get_serializer_class(self):
        from apps.lessons.serializers import LessonRatingSerializer
        return LessonRatingSerializer

    def get_queryset(self):
        from apps.lessons import selectors as lesson_selectors

        teacher = services.get_teacher(teacher_id=self.kwargs['pk'])
        return lesson_selectors.ratings_for_teacher(teacher)


class MyRatingsListView(_RatingsWithSummaryMixin, generics.ListAPIView):
    """O'qituvchi o'ziga qo'yilgan baholarni (o'quvchi yozgan fikr bilan) ko'radi."""

    permission_classes = [RequirePerm('rating.view_own')]

    def get_serializer_class(self):
        from apps.lessons.serializers import LessonRatingSerializer
        return LessonRatingSerializer

    def get_queryset(self):
        from apps.lessons import selectors as lesson_selectors

        return lesson_selectors.ratings_for_teacher(self.request.user)


class CertificateListCreateView(generics.ListCreateAPIView):
    """O'qituvchi profiliga sertifikat yuklaydi — faqat o'ziniki."""

    permission_classes = [RequirePerm('certificate.manage')]
    serializer_class = CertificateSerializer

    def get_queryset(self):
        return self.request.user.certificates.all()

    def create(self, request, *args, **kwargs):
        serializer = CertificateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        certificate = services.upload_certificate(
            teacher=request.user, file=serializer.validated_data['file'],
            title=serializer.validated_data.get('title', ''), issuer=serializer.validated_data.get('issuer', ''),
            issued_year=serializer.validated_data.get('issued_year'),
        )
        return Response(
            CertificateSerializer(certificate, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class AdminCertificateListView(generics.ListAPIView):
    """Admin: sertifikatlar ro'yxati — `?status=pending|verified|rejected` (standart: pending)."""

    permission_classes = [RequirePerm('user.manage')]
    serializer_class = AdminCertificateSerializer

    def get_queryset(self):
        from .models import TeacherCertificate

        wanted = self.request.query_params.get('status', TeacherCertificate.Status.PENDING)
        qs = TeacherCertificate.objects.select_related('teacher')
        return qs if wanted == 'all' else qs.filter(status=wanted)


class AdminCertificateVerifyView(APIView):
    permission_classes = [RequirePerm('user.manage')]

    def post(self, request, pk):
        certificate = services.review_certificate(admin=request.user, certificate_id=pk, verify=True, request=request)
        return Response(AdminCertificateSerializer(certificate, context={'request': request}).data)


class AdminCertificateRejectView(APIView):
    """`{reason}` majburiy — o'qituvchi sababni ko'radi."""

    permission_classes = [RequirePerm('user.manage')]

    def post(self, request, pk):
        certificate = services.review_certificate(
            admin=request.user, certificate_id=pk, verify=False, reason=request.data.get('reason', ''), request=request,
        )
        return Response(AdminCertificateSerializer(certificate, context={'request': request}).data)


class CertificateDeleteView(APIView):
    permission_classes = [RequirePerm('certificate.manage')]

    def delete(self, request, pk):
        services.delete_certificate(teacher=request.user, certificate_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConsentListCreateView(generics.ListCreateAPIView):
    permission_classes = [RequirePerm('consent.manage')]
    serializer_class = ConsentSerializer

    def get_queryset(self):
        return selectors.consents_for_parent(self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        consent = services.set_consent(
            parent=request.user,
            student=serializer.validated_data['student'],
            kind=serializer.validated_data['kind'],
            granted=serializer.validated_data['granted'],
            request=request,
        )
        return Response(ConsentSerializer(consent).data, status=status.HTTP_201_CREATED)


class AdminTestAccessView(APIView):
    """Admin: o'qituvchiga test yaratishni yoqadi/o'chiradi — `PATCH /admin/users/<id>/test-access/ {enabled: bool}` ->
    `{id, username, can_create_tests}`. Mavjud testlar o'z joyida qoladi; faqat yangi test yaratish (qo'lda, import, AI) yopiladi."""

    permission_classes = [RequirePerm('user.manage')]

    def patch(self, request, pk):
        from rest_framework.exceptions import NotFound

        enabled = request.data.get('enabled')
        if not isinstance(enabled, bool):
            raise ValidationError({'enabled': _("true yoki false bo'lishi kerak.")})
        try:
            user = User.objects.get(pk=pk, role=User.Role.TEACHER)
        except (User.DoesNotExist, ValueError, DjangoValidationError):
            raise NotFound(_("O'qituvchi topilmadi."))
        user.can_create_tests = enabled
        user.save(update_fields=['can_create_tests'])
        audit.record(action='user.test_access', actor=request.user, target=user, meta={'enabled': enabled}, request=request)
        return Response({'id': str(user.id), 'username': user.username, 'can_create_tests': user.can_create_tests})
