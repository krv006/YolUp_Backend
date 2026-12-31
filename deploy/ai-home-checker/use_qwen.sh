#!/usr/bin/env bash
# Uy vazifasi tekshiruvini eng arzon YAROQLI Qwen sozlamasiga o'tkazadi; shubhali natijani Claude Haiku ko'radi.
# APP serverda:  cd /var/www/edu_platform && bash deploy/ai-home-checker/use_qwen.sh
#
# 1) VARIANTS dagi sozlamalarni arzonidan boshlab 24 ta namuna ishda sinaydi (hammasi sinalsa ~20 sent; ishlab turgan
#    xizmatga tegmaydi) va birinchi yaxshisida to'xtaydi. `qwen3.7-flash:off` 2026-12-31 da o'tmadi (xatolarning 11% ini topmadi);
# 2) faqat yaxshi variant topilsa `.env` dan nusxa olib, HWCHECKER_{ROUTER,EASY,MEDIUM,HARD,VERIFICATION}_* ni almashtiradi;
# 3) xizmat ko'tarilmasa eski sozlamani o'zi qaytaradi. Audio va boshqa darajalar (HARD_VISION, MEDIUM_ALT, FALLBACK) o'zgarmaydi.
set -euo pipefail
cd "$(dirname "$0")/../.."
HERE="$(pwd)/deploy/ai-home-checker"
SRC="${CHECKER_SRC:-/var/www/ai-home-checker}"
ENVF="$SRC/.env"
COMPOSE=(docker compose -f "$HERE/docker-compose.ai.yml" --env-file "$ENVF")
KEYS='HWCHECKER_(ROUTER|EASY|MEDIUM|HARD|VERIFICATION)_(PROVIDER|MODEL|THINKING)'
# model:fikrlash (off | low | medium)
read -ra VARIANTS <<<"${QWEN_VARIANTS:-qwen3.7-flash:low qwen3.7-flash:medium qwen3.5-flash:off qwen3.8-flash:off}"
umask 077
[ -f "$ENVF" ] || { echo "!! $ENVF topilmadi" >&2; exit 1; }
D="$(mktemp -d /tmp/hwqwen.XXXXXX)"
trap 'rm -rf "$D"' EXIT

tier() { printf 'HWCHECKER_%s_PROVIDER=%s\nHWCHECKER_%s_MODEL=%s\nHWCHECKER_%s_THINKING=%s\n' "$1" "$2" "$1" "$3" "$1" "$4"; }
new_settings() {  # $1 = model, $2 = fikrlash
  local t
  tier ROUTER qwen qwen3.7-flash off
  for t in EASY MEDIUM HARD; do tier "$t" qwen "$1" "$2"; done
  tier VERIFICATION claude claude-haiku-5-5 off
}

W="$("${COMPOSE[@]}" ps -q checker-worker)"
[ -n "$W" ] || { echo "!! checker-worker ishlamayapti: avval bash deploy/ai-home-checker/update.sh" >&2; exit 1; }
IMG="$(docker inspect -f '{{.Config.Image}}' "$W")"
docker exec "$W" env | grep -vE "^(HOSTNAME|HOME|PATH|PWD|REDIS_URL|DATABASE_URL|HWCHECKER_ENABLE_CACHE|$KEYS)=" > "$D/base.env"

# Fayllar konteynerga stdin orqali beriladi; kod image ichida (/app)
try_variant() {
  { cat "$D/base.env"; echo HWCHECKER_ENABLE_CACHE=0; new_settings "$1" "$2"; } > "$D/trial.env"
  docker run --rm -i --env-file "$D/trial.env" --entrypoint sh "$IMG" -c 'cat > /tmp/trial.py && PYTHONPATH="$PWD" python /tmp/trial.py run' \
    < "$HERE/trial.py" > "$D/result" 2> "$D/errors" || true
  local code=0
  docker run --rm -i --entrypoint sh "$IMG" -c 'cat > /tmp/all; sed "/^@@RESULT@@$/,\$d" /tmp/all > /tmp/trial.py; sed "1,/^@@RESULT@@$/d" /tmp/all > /tmp/result; python /tmp/trial.py report /tmp/result' \
    < <(cat "$HERE/trial.py"; echo '@@RESULT@@'; cat "$D/result") || code=$?
  grep -oE 'failed[^:]*: .{0,200}|^[A-Za-z]*Error: .{0,140}' "$D/errors" | sed -E 's/(sk-|AIza)[A-Za-z0-9_*.-]+/***/g' | sort | uniq -c | sort -rn | head -3 || true
  return "$code"
}

MODEL=""
for v in "${VARIANTS[@]}"; do
  echo; echo ">> 1/3 sinov: $v (24 ta ish, 2-4 daqiqa)"
  if try_variant "${v%%:*}" "${v##*:}"; then MODEL="${v%%:*}"; LEVEL="${v##*:}"; break; fi
done
if [ -z "$MODEL" ]; then
  echo "NATIJA: YOQILMADI. Hech bir variant sinovdan o'tmadi, eski sozlama o'z joyida."
  exit 0
fi
echo "Tanlandi: $MODEL, fikrlash: $LEVEL"

echo ">> 2/3 yoqilmoqda"
BACKUP="$ENVF.bak-$(date +%Y%m%d-%H%M%S)"
cp "$ENVF" "$BACKUP"
{ grep -vE "^[[:space:]]*(export[[:space:]]+)?$KEYS[[:space:]]*=" "$BACKUP" || true; echo; new_settings "$MODEL" "$LEVEL"; } > "$D/new.env"
cat "$D/new.env" > "$ENVF"

active() {
  "${COMPOSE[@]}" exec -T checker-api python -c "import urllib.request as u; u.urlopen('http://localhost:8000/readyz', timeout=5)" >/dev/null 2>&1 || return 1
  "${COMPOSE[@]}" exec -T checker-worker python -c "
import sys
from hwchecker.providers.registry import resolve_tier_config as r
ok = all(r(t) == ('qwen', '$MODEL', '$LEVEL') for t in ('easy', 'medium', 'hard')) and r('verification')[1] == 'claude-haiku-5-5'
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
