#!/usr/bin/env bash
# AI-home-checker xizmatini qotirilgan versiyaga (CHECKER_COMMIT) o'tkazadi va qayta quradi.  APP serverda:
#   cd /var/www/edu_platform && bash deploy/ai-home-checker/update.sh
#
# Qadamlar: kod papkasi tekshiruvi -> git fetch + checkout CHECKER_COMMIT -> build + up -> checker-api sog'lom bo'lishini
# kutish -> backend (web) konteyneridan xizmatga ulanish tekshiruvi.
# Versiyani o'zgartirish: CHECKER_COMMIT fayliga yangi commit yozing, commit qiling, serverda `git pull` va shu skript.
# Ortga qaytish: skript oxirida eski commit chiqadi — `CHECKER_COMMIT_OVERRIDE=<eski> bash deploy/ai-home-checker/update.sh`.
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$(pwd)"
HERE="$ROOT/deploy/ai-home-checker"
SRC="${CHECKER_SRC:-/var/www/ai-home-checker}"
REPO_URL="${CHECKER_REPO_URL:-git@github.com:RJalol/AI-home-checker-multi-model-qwen-gemini-.git}"
PIN="${CHECKER_COMMIT_OVERRIDE:-$(tr -d '[:space:]' < "$HERE/CHECKER_COMMIT")}"
# Repo private: SSH deploy key bilan, parol so'ramasdan (birinchi ulanishda github.com host kaliti saqlanadi)
export GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new}"
COMPOSE=(docker compose -f "$HERE/docker-compose.ai.yml" --env-file "$SRC/.env")

echo ">> 1/5 kod papkasi: $SRC"
if [ ! -d "$SRC/.git" ]; then
  echo "   topilmadi — clone qilinmoqda ($REPO_URL)"
  GIT_TERMINAL_PROMPT=0 git clone -q "$REPO_URL" "$SRC" || {
    echo "!! clone bajarilmadi. Repo private: README.md dagi \"Private repo\" bo'limi bo'yicha deploy key qo'shing." >&2
    exit 1
  }
fi
if [ ! -f "$SRC/.env" ]; then
  echo "!! $SRC/.env yo'q — README.md dagi 2-qadam bo'yicha yarating (chmod 600)." >&2
  exit 1
fi
if [ -n "$(git -C "$SRC" status --porcelain --untracked-files=no)" ]; then
  echo "!! $SRC da qo'lda o'zgartirilgan fayllar bor (git status). Ular yo'qolmasin — avval ko'rib chiqing." >&2
  git -C "$SRC" status --short --untracked-files=no >&2
  exit 1
fi
OLD="$(git -C "$SRC" rev-parse HEAD)"

echo ">> 2/5 git fetch + checkout ${PIN:0:7} (hozir: ${OLD:0:7})"
if ! git -C "$SRC" cat-file -e "$PIN^{commit}" 2>/dev/null; then
  if ! GIT_TERMINAL_PROMPT=0 git -C "$SRC" fetch -q origin; then
    echo "!! git fetch bajarilmadi. Repo private: serverga faqat o'qish huquqli deploy key kerak (README.md, \"Private repo\")." >&2
    echo "   Hozirgi remote: $(git -C "$SRC" remote get-url origin)" >&2
    exit 1
  fi
fi
git -C "$SRC" checkout -q --detach "$PIN"
[ "$(git -C "$SRC" rev-parse HEAD)" = "$(git -C "$SRC" rev-parse "$PIN^{commit}")" ] || { echo "!! checkout bajarilmadi" >&2; exit 1; }

if ! docker network inspect edu_platform_default >/dev/null 2>&1; then
  echo "!! edu_platform_default tarmog'i yo'q — avval backend'ni ishga tushiring (bash scripts/update.sh)." >&2
  exit 1
fi

echo ">> 3/5 build + up"
"${COMPOSE[@]}" up -d --build --remove-orphans

echo ">> 4/5 checker-api ishga tushishi kutilmoqda"
cid="$("${COMPOSE[@]}" ps -q checker-api)"
status=unknown
for _ in $(seq 1 40); do
  status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo unknown)"
  [ "$status" = healthy ] && break
  if [ "$status" = exited ] || [ "$status" = dead ]; then break; fi
  sleep 5
done
if [ "$status" != healthy ]; then
  echo "!! checker-api holati: $status. Oxirgi loglar:" >&2
  "${COMPOSE[@]}" logs --tail 60 checker-api >&2 || true
  echo "   Ortga qaytish: CHECKER_COMMIT_OVERRIDE=$OLD bash deploy/ai-home-checker/update.sh" >&2
  exit 1
fi
"${COMPOSE[@]}" ps

echo ">> 5/5 backend -> checker-api ulanishi"
if [ -f "$ROOT/deploy/app_server/.env" ]; then
  if (cd "$ROOT/deploy/app_server" && docker compose exec -T web python -c "
import sys, urllib.request
sys.exit(0 if urllib.request.urlopen('http://checker-api:8000/readyz', timeout=5).status == 200 else 1)"); then
    echo "   web -> http://checker-api:8000/readyz: OK (DB va Redis ham ishlayapti)"
  else
    echo "!! web konteyneri checker-api ga ulana olmadi yoki xizmat tayyor emas (tarmoq, DB, Redis). HOMEWORK_AI_URL ni tekshiring." >&2
    exit 1
  fi
else
  echo "   deploy/app_server/.env yo'q — tekshiruv o'tkazib yuborildi"
fi

echo ">> Tayyor: AI-home-checker $(git -C "$SRC" log -1 --format='%h %ad %s' --date=short)"
echo "   Oldingi versiya: ${OLD:0:7}  (ortga: CHECKER_COMMIT_OVERRIDE=$OLD bash deploy/ai-home-checker/update.sh)"
