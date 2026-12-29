#!/usr/bin/env bash
# Uy vazifasi tekshiruvini eng arzon sozlamaga o'tkazadi: `qwen3.7-flash` tekshiradi, shubhali natijani Claude Haiku ko'radi.
# APP serverda:  cd /var/www/edu_platform && bash deploy/ai-home-checker/use_qwen.sh
#
# 1) 24 ta namuna ishni yangi sozlama bilan sinaydi (~3-5 sent; ishlab turgan xizmatga tegmaydi);
# 2) faqat sinov yaxshi chiqsa `.env` dan nusxa olib, HWCHECKER_{ROUTER,EASY,MEDIUM,HARD,VERIFICATION}_* ni almashtiradi;
# 3) xizmat ko'tarilmasa eski sozlamani o'zi qaytaradi. Audio va boshqa darajalar (HARD_VISION, MEDIUM_ALT, FALLBACK) o'zgarmaydi.
set -euo pipefail
cd "$(dirname "$0")/../.."
HERE="$(pwd)/deploy/ai-home-checker"
SRC="${CHECKER_SRC:-/var/www/ai-home-checker}"
ENVF="$SRC/.env"
COMPOSE=(docker compose -f "$HERE/docker-compose.ai.yml" --env-file "$ENVF")
KEYS='HWCHECKER_(ROUTER|EASY|MEDIUM|HARD|VERIFICATION)_(PROVIDER|MODEL|THINKING)'
umask 077
[ -f "$ENVF" ] || { echo "!! $ENVF topilmadi" >&2; exit 1; }
D="$(mktemp -d /tmp/hwqwen.XXXXXX)"
trap 'rm -rf "$D"' EXIT

tier() { printf 'HWCHECKER_%s_PROVIDER=%s\nHWCHECKER_%s_MODEL=%s\nHWCHECKER_%s_THINKING=off\n' "$1" "$2" "$1" "$3" "$1"; }
new_settings() {
  local t
  for t in ROUTER EASY MEDIUM HARD; do tier "$t" qwen qwen3.7-flash; done
  tier VERIFICATION claude claude-haiku-5-5
}

W="$("${COMPOSE[@]}" ps -q checker-worker)"
[ -n "$W" ] || { echo "!! checker-worker ishlamayapti: avval bash deploy/ai-home-checker/update.sh" >&2; exit 1; }
IMG="$(docker inspect -f '{{.Config.Image}}' "$W")"
docker exec "$W" env | grep -vE "^(HOSTNAME|HOME|PATH|PWD|REDIS_URL|DATABASE_URL|HWCHECKER_ENABLE_CACHE|$KEYS)=" > "$D/trial.env"
{ echo HWCHECKER_ENABLE_CACHE=0; new_settings; } >> "$D/trial.env"

echo ">> 1/3 sinov ketyapti (24 ta ish, 2-5 daqiqa)"
# Fayllar konteynerga stdin orqali beriladi; kod image ichida (/app)
docker run --rm -i --env-file "$D/trial.env" --entrypoint sh "$IMG" -c 'cat > /tmp/trial.py && PYTHONPATH="$PWD" python /tmp/trial.py run' \
  < "$HERE/trial.py" > "$D/result" 2> "$D/errors" || true
code=0
docker run --rm -i --entrypoint sh "$IMG" -c 'cat > /tmp/all; sed "/^@@RESULT@@$/,\$d" /tmp/all > /tmp/trial.py; sed "1,/^@@RESULT@@$/d" /tmp/all > /tmp/result; python /tmp/trial.py report /tmp/result' \
  < <(cat "$HERE/trial.py"; echo '@@RESULT@@'; cat "$D/result") || code=$?
grep -oE 'failed[^:]*: .{0,140}|^[A-Za-z]*Error: .{0,140}' "$D/errors" | sed -E 's/(sk-|AIza)[A-Za-z0-9_*.-]+/***/g' | sort | uniq -c | sort -rn | head -5 || true
if [ "$code" -ne 0 ]; then
  echo "NATIJA: YOQILMADI. Eski sozlama o'z joyida, hech narsa o'zgarmadi."
  exit 0
fi

echo ">> 2/3 yoqilmoqda"
BACKUP="$ENVF.bak-$(date +%Y%m%d-%H%M%S)"
cp "$ENVF" "$BACKUP"
{ grep -vE "^[[:space:]]*(export[[:space:]]+)?$KEYS[[:space:]]*=" "$BACKUP" || true; echo; new_settings; } > "$D/new.env"
cat "$D/new.env" > "$ENVF"

active() {
  "${COMPOSE[@]}" exec -T checker-api python -c "import urllib.request as u; u.urlopen('http://localhost:8000/readyz', timeout=5)" >/dev/null 2>&1 || return 1
  "${COMPOSE[@]}" exec -T checker-worker python -c "
import sys
from hwchecker.providers.registry import resolve_tier_config as r
ok = all(r(t)[:2] == ('qwen', 'qwen3.7-flash') for t in ('router', 'easy', 'medium', 'hard')) and r('verification')[1] == 'claude-haiku-5-5'
sys.exit(0 if ok else 1)" >/dev/null 2>&1
}

echo ">> 3/3 xizmat qayta ishga tushmoqda"
if "${COMPOSE[@]}" up -d > "$D/up.log" 2>&1; then
  for _ in $(seq 1 "${WAIT_TRIES:-30}"); do
    if active; then
      echo "NATIJA: YOQILDI. Uy vazifalarini endi Qwen tekshiradi."
      echo "Ortga qaytarish: cat $BACKUP > $ENVF && ${COMPOSE[*]} up -d"
      exit 0
    fi
    sleep 4
  done
fi
tail -5 "$D/up.log" >&2
cat "$BACKUP" > "$ENVF"
"${COMPOSE[@]}" up -d > /dev/null 2>&1 || true
echo "NATIJA: YOQILMADI, xizmat ko'tarilmadi. Eski sozlama qaytarildi."
exit 1
