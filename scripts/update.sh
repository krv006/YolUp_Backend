#!/usr/bin/env bash
# Serverda kodni bitta buyruq bilan yangilash (mavjud o'rnatishda):  make update
#
# Qaysi server ekanini o'zi aniqlaydi (yoki aniq bering: make update SERVER=app|media|single):
#   app    — APP (CORE) server:  deploy/app_server/.env bor    -> web, ws, cron, db, redis, caddy
#   media  — MEDIA server:       deploy/media_server/.env bor  -> livekit, rec, rec-cron, transcoder, caddy
#   single — eski bitta server:  ildizdagi .env + docker-compose.prod.yml
# Ikki serverli prod'da TARTIB: avval APP (migratsiyani `web` bajaradi), keyin MEDIA.
#
# Qadamlar: git pull -> build + up (APP/single'da backend ishga tushganda migrate qiladi) -> sog'lom bo'lishini kutish ->
# Caddy konfigini qayta o'qish -> tekshiruv (qo'llanmagan migratsiya yo'q, Django check).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

SERVER="${SERVER:-}"
if [ -z "$SERVER" ]; then
  found=()
  [ -f deploy/app_server/.env ] && found+=(app)
  [ -f deploy/media_server/.env ] && found+=(media)
  if [ "${#found[@]}" -eq 0 ] && [ -f .env ]; then found+=(single); fi
  if [ "${#found[@]}" -ne 1 ]; then
    echo "!! Server turini aniqlab bo'lmadi (topildi: ${found[*]:-hech narsa})." >&2
    echo "   Aniq bering: make update SERVER=app   yoki   SERVER=media   yoki   SERVER=single" >&2
    exit 1
  fi
  SERVER="${found[0]}"
fi

case "$SERVER" in
  app)    DIR="$ROOT/deploy/app_server";   COMPOSE="docker compose";                              HEALTH=web ;;
  media)  DIR="$ROOT/deploy/media_server"; COMPOSE="docker compose";                              HEALTH=rec ;;
  single) DIR="$ROOT";                     COMPOSE="docker compose -f docker-compose.prod.yml";   HEALTH=backend ;;
  *) echo "!! SERVER faqat app | media | single bo'lishi mumkin (berildi: $SERVER)" >&2; exit 1 ;;
esac
if [ ! -f "$DIR/.env" ]; then
  echo "!! $DIR/.env topilmadi — avval .env.example asosida yarating (DOKUMENTATSIYA.md)." >&2
  exit 1
fi
echo ">> Server: $SERVER ($DIR)"

echo ">> 1/5 git pull"
git pull --ff-only

cd "$DIR"
echo ">> 2/5 build + up (birinchi build bir necha daqiqa oladi)"
$COMPOSE up -d --build

echo ">> 3/5 '$HEALTH' ishga tushishi kutilmoqda"
cid="$($COMPOSE ps -q "$HEALTH")"
status=unknown
for _ in $(seq 1 60); do
  # healthcheck bo'lsa — healthy, bo'lmasa (rec) — running yetarli
  status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo unknown)"
  [ "$status" = healthy ] && break
  [ "$status" = running ] && sleep 10 && status="$(docker inspect -f '{{.State.Status}}' "$cid")" && [ "$status" = running ] && break
  if [ "$status" = exited ] || [ "$status" = dead ]; then break; fi
  sleep 5
done
if [ "$status" != healthy ] && [ "$status" != running ]; then
  echo "!! '$HEALTH' ishga tushmadi (holat: $status). Oxirgi loglar:" >&2
  $COMPOSE logs --tail 80 "$HEALTH" >&2
  exit 1
fi

echo ">> 4/5 Caddy konfigi qayta o'qilmoqda"
$COMPOSE exec -T caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile

echo ">> 5/5 tekshiruv"
if [ "$SERVER" != media ]; then
  # Avval o'zgaruvchiga: `... | grep -q` pipefail bilan yolg'on "toza" beradi (grep erta chiqsa yoki buyruq yiqilsa),
  # alohida yozilganda esa buyruq xatosi `set -e` bilan skriptni to'xtatadi
  plan="$($COMPOSE exec -T "$HEALTH" python manage.py showmigrations --plan)"
  if grep -q '^\[ \]' <<<"$plan"; then
    echo "!! qo'llanmagan migratsiyalar bor:" >&2
    grep '^\[ \]' <<<"$plan" >&2
    exit 1
  fi
  if ! grep -q '^INVITE_BASE_URL=' .env; then
    echo "!! Eslatma: $DIR/.env da INVITE_BASE_URL yo'q — taklif havolalari landing (https://yolup.uz/j/...) ga ketadi."
    echo "   Veb-ilova domenini yozing:  echo 'INVITE_BASE_URL=https://<veb-ilova-domeni>' >> $DIR/.env  va qayta: make update"
  fi
fi
$COMPOSE exec -T "$HEALTH" python manage.py check
$COMPOSE ps

echo
if [ "$SERVER" = app ]; then
  echo ">> Tayyor: APP server yangilandi. Endi MEDIA serverda ham:  cd /var/www/edu_platform && make update"
else
  echo ">> Tayyor: $SERVER server yangilandi."
fi
