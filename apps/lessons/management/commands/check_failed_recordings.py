"""Birlashtirib bo'lmagan yoki to'liq birlashmagan yozuvlar haqida adminlarga bildiradi.

    python manage.py check_failed_recordings

`recover_recordings` har yozuvga ko'pi bilan `MERGE_MAX_ATTEMPTS` marta urinadi. Shundan keyin ham `FAILED` bo'lib qolgan
yozuv o'zi tuzalmaydi — dars yozuvi yo'qolishi mumkin, shuning uchun admin xabardor qilinadi (har yozuv uchun bir marta
tekshiriladi, 7 kun ichida takrorlanmaydi). Bildirishnoma yuborib bo'lmasa ham log yoziladi va keyingi ishga tushishda
qayta urinadi. `merge_warning` li (tayyor, lekin to'liq bo'lmasligi mumkin) yozuvlar yaratilganidan 14 kun ichida xabar qilinadi.
"""
import logging
from datetime import timedelta
from html import escape

from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User
from apps.live.services import ANNOUNCE_RETRY_FOR, MERGE_MAX_ATTEMPTS, MERGE_STUCK_AFTER

from ...models import LessonRecording
from ...transcode import CONVERTING

logger = logging.getLogger('apps')
REPEAT_SECONDS = 7 * 24 * 3600
REPORT_BATCH = 50  # bitta ishga tushishda bitta xabarga kiradigan yozuvlar
PARTIAL_REPORT_FOR = timedelta(days=14)


class Command(BaseCommand):
    help = "Qayta urinishlardan keyin ham birlashmagan (FAILED) yozuvlar haqida adminlarga bildirishnoma yuboradi."

    def handle(self, *args, **options):
        self._report_failed()
        self._report_partial()
        self._report_unannounced()
        self._report_unconverted()

    def _report_unconverted(self):
        """MP4 ga o'tmagan yozuvlar: asl WebM bilan ochiladi, lekin iOS uni ijro etmaydi."""
        broken = (
            LessonRecording.objects.select_related('lesson__course')
            .filter(status=LessonRecording.Status.COMPLETED, mp4_file_name='', created_at__gt=timezone.now() - PARTIAL_REPORT_FOR)
            .exclude(mp4_error__in=['', CONVERTING]).order_by('created_at')
        )
        fresh, keys = self._claim(broken, 'recording-mp4-alert')
        if not fresh:
            return
        for rec in fresh:
            logger.error("recording %s MP4 ga o'tmadi: %s", rec.pk, rec.mp4_error[:200])
        names = ', '.join(escape(rec.lesson.title or rec.lesson.course.title) for rec in fresh[:5])
        more = f' va yana {len(fresh) - 5} ta' if len(fresh) > 5 else ''
        self._notify(f"{len(fresh)} ta dars yozuvi MP4 ga o'tmadi (iPhone'da ochilmaydi): {names}{more}.", keys)

    def _report_unannounced(self):
        """Tayyor, lekin guruhga e'lon qilib bo'lmagan (qayta urinish muddati tugagan) yozuvlar."""
        now = timezone.now()
        silent = (
            LessonRecording.objects.select_related('lesson__course')
            .filter(status=LessonRecording.Status.COMPLETED, post_to_chat=True, announced_at__isnull=True,
                    announce_failed_at__lt=now - ANNOUNCE_RETRY_FOR, announce_failed_at__gt=now - PARTIAL_REPORT_FOR)
            .order_by('announce_failed_at')
        )
        fresh, keys = self._claim(silent, 'recording-unannounced-alert')
        if not fresh:
            return
        for rec in fresh:
            logger.error("recording %s e'lon qilinmadi, qayta urinish to'xtatildi", rec.pk)
        names = ', '.join(escape(rec.lesson.title or rec.lesson.course.title) for rec in fresh[:5])
        more = f' va yana {len(fresh) - 5} ta' if len(fresh) > 5 else ''
        self._notify(f"{len(fresh)} ta dars yozuvi tayyor, lekin guruhga e'lon qilinmadi: {names}{more}.", keys)

    def _claim(self, queryset, prefix: str) -> tuple[list, list]:
        """Hali xabar qilinmagan yozuvlardan ko'pi bilan `REPORT_BATCH` tasini belgilab oladi: `(yozuvlar, cache kalitlari)`.
        Queryni oldindan kesmaymiz: allaqachon xabar qilingan eskilari ro'yxatni to'ldirib, yangilariga navbat bermas edi."""
        fresh, keys = [], []
        for rec in queryset.iterator(chunk_size=200):
            key = f'{prefix}:{rec.pk}'
            if cache.add(key, 1, REPEAT_SECONDS):
                fresh.append(rec)
                keys.append(key)
                if len(fresh) == REPORT_BATCH:
                    break
        return fresh, keys

    def _report_failed(self):
        # `MERGING`/`RECORDING` ham: oxirgi urinishda jarayon o'lsa yozuv `FAILED` ga o'tmay qoladi va endi hech kim olmaydi
        stuck = (
            LessonRecording.objects.select_related('lesson__course')
            .filter(merge_attempts__gte=MERGE_MAX_ATTEMPTS)
            .filter(
                Q(status=LessonRecording.Status.FAILED)
                | Q(status__in=[LessonRecording.Status.MERGING, LessonRecording.Status.RECORDING],
                    updated_at__lt=timezone.now() - MERGE_STUCK_AFTER)
            )
            .order_by('updated_at')
        )
        fresh, keys = self._claim(stuck, 'recording-failed-alert')
        if not fresh:
            return
        for rec in fresh:
            logger.error('recording %s birlashmadi (%d urinish): %s', rec.pk, rec.merge_attempts, (rec.error or '')[:200])
        names = ', '.join(escape(rec.lesson.title or rec.lesson.course.title) for rec in fresh[:5])
        more = f' va yana {len(fresh) - 5} ta' if len(fresh) > 5 else ''
        text = (f"{len(fresh)} ta dars yozuvi {MERGE_MAX_ATTEMPTS} urinishdan keyin ham birlashtirilmadi: {names}{more}. "
                "Xom fayllar serverda saqlangan; xato matni admin panelida (Dars yozuvlari).")
        self._notify(text, keys)

    def _report_partial(self):
        partial = (
            LessonRecording.objects.select_related('lesson__course')
            .filter(status=LessonRecording.Status.COMPLETED, created_at__gt=timezone.now() - PARTIAL_REPORT_FOR)
            .exclude(merge_warning='').order_by('created_at')
        )
        fresh, keys = self._claim(partial, 'recording-partial-alert')
        if not fresh:
            return
        for rec in fresh:
            logger.error("recording %s to'liq birlashmagan bo'lishi mumkin: %s", rec.pk, rec.merge_warning[:200])
        names = ', '.join(escape(rec.lesson.title or rec.lesson.course.title) for rec in fresh[:5])
        more = f' va yana {len(fresh) - 5} ta' if len(fresh) > 5 else ''
        text = (f"{len(fresh)} ta dars yozuvi to'liq birlashmagan bo'lishi mumkin: {names}{more}. "
                "Xom fayllar o'chirilmaydi; sababi admin panelida (Dars yozuvlari).")
        self._notify(text, keys)

    def _notify(self, text: str, keys: list):
        """Adminlarga yuboradi; hech kimga yetmasa "yuborildi" belgilari olib tashlanadi (keyingi safar qayta urinadi)."""
        admins = list(User.objects.filter(role=User.Role.ADMIN, is_active=True))
        if not admins:
            return
        from apps.notifications.services import send_notification

        delivered = 0
        for admin in admins:
            try:
                send_notification(
                    sender=admins[0], description=text, target_type='user', user_id=admin.id, kind='recording_failed',
                )
                delivered += 1
            except Exception:  # noqa: BLE001 — bildirishnoma xatosi tekshiruvni to'xtatmasin
                logger.exception('recording_failed alert yuborilmadi: %s', admin.id)
        if not delivered:
            cache.delete_many(keys)
            return
        self.stdout.write(f'{len(keys)} ta yozuv haqida xabar yuborildi')
