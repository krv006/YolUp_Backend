#!/usr/bin/env bash
# Serverda kodni bitta buyruq bilan yangilash (mavjud o'rnatishda):  make update
#   1) git pull  2) build + qayta ko'tarish (backend ishga tushganda migrate + collectstatic qiladi)
#   3) backend sog'lom bo'lishini kutish  4) Caddy konfigini qayta o'qish (yangi `respond 404` qoidalari)
#   5) tekshiruv: qo'llanmagan migratsiya yo'q, Django check, /api/health/
set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE="docker compose -f docker-compose.prod.yml"

if [ ! -f .env ]; then
  echo "!! .env topilmadi — birinchi o'rnatish uchun: make deploy" >&2
  exit 1
fi

echo ">> 1/5 git pull"
git pull --ff-only

echo ">> 2/5 build + up (birinchi build bir necha daqiqa oladi)"
$COMPOSE up -d --build --remove-orphans

echo ">> 3/5 backend sog'lom bo'lishi kutilmoqda (migrate shu yerda bajariladi)"
cid="$($COMPOSE ps -q backend)"
for i in $(seq 1 60); do
  status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo unknown)"
  [ "$status" = healthy ] && break
  if [ "$status" = exited ] || [ "$status" = dead ]; then
    echo "!! backend to'xtab qoldi. Oxirgi loglar:" >&2
    $COMPOSE logs --tail 80 backend >&2
    exit 1
  fi
  sleep 5
done
if [ "$status" != healthy ]; then
  echo "!! backend 5 daqiqada sog'lom bo'lmadi (holat: $status). Oxirgi loglar:" >&2
  $COMPOSE logs --tail 80 backend >&2
  exit 1
fi

echo ">> 4/5 Caddy konfigi qayta o'qilmoqda"
$COMPOSE exec -T caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile

echo ">> 5/5 tekshiruv"
if $COMPOSE exec -T backend python manage.py showmigrations --plan | grep -q '^\[ \]'; then
  echo "!! qo'llanmagan migratsiyalar bor:" >&2
  $COMPOSE exec -T backend python manage.py showmigrations --plan | grep '^\[ \]' >&2
  exit 1
fi
$COMPOSE exec -T backend python manage.py check
$COMPOSE ps

if ! grep -q '^INVITE_BASE_URL=' .env; then
  echo
  echo "!! Eslatma: .env da INVITE_BASE_URL yo'q — taklif havolalari landing (https://yolup.uz/j/...) ga ketadi."
  echo "   Veb-ilova domenini yozing, masalan:  echo 'INVITE_BASE_URL=https://<veb-ilova-domeni>' >> .env && make update"
fi

echo
echo ">> Tayyor: hammasi yangilandi."
