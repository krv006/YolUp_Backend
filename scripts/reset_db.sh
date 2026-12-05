#!/usr/bin/env bash
# Serverdagi HAMMA ma'lumotni o'chirib, toza holatdan boshlash:  make reset-db   (yoki: bash scripts/reset_db.sh)
#
# Qaysi server ekanini update.sh kabi o'zi aniqlaydi (aniq: SERVER=app|media):
#   app   (RS 2000) — Postgres bazasi to'liq o'chiriladi (sxema qayta yaratiladi), Redis tozalanadi, yuklangan fayllar
#                     (media volume) o'chiriladi, migratsiya qo'llanadi va boshlang'ich hisoblar yaratiladi (seed_users).
#   media (RS 4000) — dars yozuvlari fayllari (recordings volume) o'chiriladi.
# Ikkala serverda ham ishga tushiring. TARTIB: avval MEDIA (yozuv yozayotgan xizmatlar to'xtaydi), keyin APP.
#
# Qaytarib bo'lmaydi. Shuning uchun:
#   - "HAMMASINI OCHIR" deb yozib tasdiqlash so'raladi (avtomatik: CONFIRM=yes);
#   - APP da o'chirishdan oldin baza zaxirasi olinadi: /var/backups/yolup/reset-<sana>.sql.gz (o'chirmasdan: NO_BACKUP=1);
#   - seed_users kerak bo'lmasa: NO_SEED=1.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

SERVER="${SERVER:-}"
if [ -z "$SERVER" ]; then
  found=()
  [ -f deploy/app_server/.env ] && found+=(app)
  [ -f deploy/media_server/.env ] && found+=(media)
  if [ "${#found[@]}" -ne 1 ]; then
    echo "!! Server turini aniqlab bo'lmadi (topildi: ${found[*]:-hech narsa}). Aniq bering: SERVER=app yoki SERVER=media" >&2
    exit 1
  fi
  SERVER="${found[0]}"
fi
case "$SERVER" in
  app)   DIR="$ROOT/deploy/app_server";   WHAT="Postgres bazasi, Redis, yuklangan fayllar (media)" ;;
  media) DIR="$ROOT/deploy/media_server"; WHAT="dars yozuvlari fayllari (recordings)" ;;
  *) echo "!! SERVER faqat app | media bo'lishi mumkin (berildi: $SERVER)" >&2; exit 1 ;;
esac
cd "$DIR"
COMPOSE="docker compose"

echo "!! DIQQAT: $(hostname) — $SERVER server. O'chiriladi: $WHAT."
echo "!! Bu amalni qaytarib bo'lmaydi."
if [ "${CONFIRM:-}" != yes ]; then
  read -r -p "Davom etish uchun HAMMASINI OCHIR deb yozing: " answer
  [ "$answer" = "HAMMASINI OCHIR" ] || { echo "Bekor qilindi."; exit 1; }
fi

if [ "$SERVER" = media ]; then
  echo ">> 1/3 yozuv xizmatlari to'xtatilmoqda"
  $COMPOSE stop rec rec-cron transcoder
  echo ">> 2/3 recordings volume tozalanmoqda"
  $COMPOSE run --rm --no-deps --entrypoint sh rec -c 'find /app/recordings -mindepth 1 -delete'
  echo ">> 3/3 xizmatlar qayta ishga tushmoqda"
  $COMPOSE up -d
  echo ">> Tayyor: MEDIA server tozalandi. Endi APP serverda:  cd /var/www/edu_platform && bash scripts/reset_db.sh"
  exit 0
fi

if [ "${NO_BACKUP:-}" != 1 ]; then
  mkdir -p /var/backups/yolup
  backup="/var/backups/yolup/reset-$(date +%Y%m%d-%H%M%S).sql.gz"
  echo ">> 1/6 zaxira: $backup"
  $COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' | gzip > "$backup"
  [ -s "$backup" ] || { echo "!! zaxira bo'sh chiqdi — hech narsa o'chirilmadi" >&2; exit 1; }
else
  echo ">> 1/6 zaxira olinmadi (NO_BACKUP=1)"
fi

echo ">> 2/6 web, ws, cron to'xtatilmoqda"
$COMPOSE stop web ws cron

echo ">> 3/6 baza o'chirilmoqda (sxema qayta yaratiladi)"
$COMPOSE exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"'

echo ">> 4/6 Redis va yuklangan fayllar tozalanmoqda"
$COMPOSE restart redis   # Redis diskka yozmaydi: qayta ishga tushsa bo'sh
$COMPOSE run --rm --no-deps --entrypoint sh web -c 'find /app/media -mindepth 1 -delete'

echo ">> 5/6 xizmatlar ishga tushmoqda (web migratsiyani qo'llaydi)"
$COMPOSE up -d
cid="$($COMPOSE ps -q web)"
for _ in $(seq 1 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$cid" 2>/dev/null)" = healthy ] && break
  sleep 5
done
[ "$(docker inspect -f '{{.State.Health.Status}}' "$cid")" = healthy ] || { echo "!! web ishga tushmadi:" >&2; $COMPOSE logs --tail 80 web >&2; exit 1; }

if [ "${NO_SEED:-}" != 1 ]; then
  echo ">> 6/6 boshlang'ich hisoblar (seed_users, parol: 1)"
  $COMPOSE exec -T web python manage.py seed_users
else
  echo ">> 6/6 seed o'tkazib yuborildi (NO_SEED=1)"
fi
echo ">> Tayyor: APP server toza."
