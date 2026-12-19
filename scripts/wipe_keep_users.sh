#!/usr/bin/env bash
# APP serverda: foydalanuvchilar (login, parol, profil) QOLADI, qolgan hamma ma'lumot o'chadi:
#   bash scripts/wipe_keep_users.sh            (yoki: make wipe-data)
#   DRY_RUN=1 bash scripts/wipe_keep_users.sh  faqat nima o'chishini ko'rsatadi, hech narsaga tegmaydi
#
# O'chadi: kurslar, darslar, testlar, vazifalar, imtihonlar, chat, bildirishnomalar, to'lovlar, murojaatlar va ularning
# fayllari (media; `avatars` va `certificates` papkalari qoladi). Nima qolishining to'liq ro'yxati:
# apps/core/management/commands/wipe_data_keep_accounts.py
#
# Avval baza zaxirasi olinadi: /var/backups/yolup/wipe-<sana>.sql.gz. Media fayllar zaxirasi OLINMAYDI.
# Dars yozuvlari fayllari MEDIA serverda — ular u yerda `bash scripts/reset_db.sh` bilan o'chiriladi.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f deploy/app_server/.env ] || { echo "!! Bu APP server emas (deploy/app_server/.env yo'q)" >&2; exit 1; }
cd deploy/app_server
COMPOSE="docker compose"

echo ">> Nima o'chadi va nima qoladi:"
$COMPOSE exec -T web python manage.py wipe_data_keep_accounts
[ "${DRY_RUN:-}" = 1 ] && exit 0

echo
echo "!! DIQQAT: $(hostname). Yuqoridagi ma'lumotlar va ularning fayllari o'chiriladi. Foydalanuvchilar qoladi."
read -r -p "Davom etish uchun MALUMOTNI OCHIR deb yozing: " answer
[ "$answer" = "MALUMOTNI OCHIR" ] || { echo "Bekor qilindi."; exit 1; }

# Xato bo'lsa ham sayt to'xtab qolmasin
trap 'echo ">> xizmatlar ishga tushirilmoqda"; $COMPOSE up -d' EXIT

echo ">> 1/4 web, ws, cron to'xtatilmoqda"
$COMPOSE stop web ws cron

mkdir -p /var/backups/yolup
backup="/var/backups/yolup/wipe-$(date +%Y%m%d-%H%M%S).sql.gz"
echo ">> 2/4 zaxira: $backup"
(umask 077; $COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' </dev/null | gzip > "$backup")
# `grep -c` oqimni oxirigacha o'qiydi (`-q` pipefail bilan yolg'on xato beradi)
[ "$(gunzip -c "$backup" | grep -c 'PostgreSQL database dump complete')" -ge 1 ] \
  || { echo "!! zaxira to'liq emas — hech narsa o'chirilmadi" >&2; exit 1; }

echo ">> 3/4 ma'lumotlar o'chirilmoqda"
$COMPOSE run --rm --no-deps -T -v "$backup:/tmp/backup.sql.gz:ro" web \
  python manage.py wipe_data_keep_accounts --confirm --backup-file /tmp/backup.sql.gz </dev/null

echo ">> 4/4 fayllar va Redis tozalanmoqda"
$COMPOSE run --rm --no-deps -T --entrypoint sh web \
  -c 'find /app/media -mindepth 1 -maxdepth 1 ! -name avatars ! -name certificates -exec rm -rf {} +' </dev/null
$COMPOSE restart redis

echo ">> Tayyor. Zaxira: $backup"
