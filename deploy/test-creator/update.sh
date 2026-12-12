#!/usr/bin/env bash
# Test-creator xizmatini qotirilgan versiyaga (TC_COMMIT) o'tkazadi va qayta quradi.  APP serverda:
#   cd /var/www/edu_platform && bash deploy/test-creator/update.sh
#
# Qadamlar: kod papkasi tekshiruvi -> git fetch + checkout TC_COMMIT -> build + up (migratsiya tc-api ichida) ->
# tc-api sog'lom bo'lishini kutish -> backend (web) konteyneridan xizmatga ulanish tekshiruvi.
# Versiyani o'zgartirish: TC_COMMIT fayliga yangi commit yozing, commit qiling, serverda `git pull` va shu skript.
# Repo private: server uni SSH deploy key bilan oladi (README.md). Kalit bo'lmasa commit'ni git bundle bilan
# olib kelish mumkin: `git -C /var/www/test-creator fetch <bundle> main` — skript commit bor bo'lsa fetch qilmaydi.
# Ortga qaytish: skript oxirida eski commit chiqadi — `TC_COMMIT_OVERRIDE=<eski> bash deploy/test-creator/update.sh`
# (eski versiyaga qaytganda yangi alembic migratsiyalari bazada qoladi — ular faqat ustun qo'shadi).
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$(pwd)"
HERE="$ROOT/deploy/test-creator"
SRC="${TC_SRC:-/var/www/test-creator}"
REPO_URL="${TC_REPO_URL:-git@github.com:RJalol/Test-creator.git}"
PIN="${TC_COMMIT_OVERRIDE:-$(tr -d '[:space:]' < "$HERE/TC_COMMIT")}"
export GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new}"
COMPOSE=(docker compose -f "$HERE/docker-compose.tc.yml" --env-file "$SRC/.env")

echo ">> 1/5 kod papkasi: $SRC"
if [ ! -d "$SRC/.git" ]; then
  echo "!! $SRC git repo emas. README.md dagi \"Kodni serverga olish\" bo'limi bo'yicha clone qiling (.env ni ko'chiring)." >&2
  exit 1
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

echo ">> 2/5 checkout ${PIN:0:7} (hozir: ${OLD:0:7})"
if ! git -C "$SRC" cat-file -e "$PIN^{commit}" 2>/dev/null; then
  if ! GIT_TERMINAL_PROMPT=0 git -C "$SRC" fetch -q origin; then
    echo "!! git fetch bajarilmadi. Repo private: serverga faqat o'qish huquqli deploy key kerak (README.md)." >&2
    echo "   Hozirgi remote: $(git -C "$SRC" remote get-url origin 2>/dev/null || echo "yo'q")  ($REPO_URL)" >&2
    exit 1
  fi
fi
git -C "$SRC" checkout -q --detach "$PIN"
[ "$(git -C "$SRC" rev-parse HEAD)" = "$(git -C "$SRC" rev-parse "$PIN^{commit}")" ] || { echo "!! checkout bajarilmadi" >&2; exit 1; }

if ! docker network inspect edu_platform_default >/dev/null 2>&1; then
  echo "!! edu_platform_default tarmog'i yo'q — avval backend'ni ishga tushiring (bash scripts/update.sh)." >&2
  exit 1
fi

echo ">> 3/5 build + up (birinchi build bir necha daqiqa)"
"${COMPOSE[@]}" up -d --build --remove-orphans

echo ">> 4/5 tc-api ishga tushishi kutilmoqda (migratsiya + standartlar, 1-2 daqiqa)"
cid="$("${COMPOSE[@]}" ps -q tc-api)"
status=unknown
for _ in $(seq 1 60); do
  status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo unknown)"
  [ "$status" = healthy ] && break
  if [ "$status" = exited ] || [ "$status" = dead ]; then break; fi
  sleep 5
done
if [ "$status" != healthy ]; then
  echo "!! tc-api holati: $status. Oxirgi loglar:" >&2
  "${COMPOSE[@]}" logs --tail 60 tc-api >&2 || true
  echo "   Ortga qaytish: TC_COMMIT_OVERRIDE=$OLD bash deploy/test-creator/update.sh" >&2
  exit 1
fi
"${COMPOSE[@]}" ps

echo ">> 5/5 backend -> tc-api ulanishi"
if [ -f "$ROOT/deploy/app_server/.env" ]; then
  if (cd "$ROOT/deploy/app_server" && docker compose exec -T web python -c "
import sys, urllib.request
sys.exit(0 if urllib.request.urlopen('http://tc-api:8000/health', timeout=5).status == 200 else 1)"); then
    echo "   web -> http://tc-api:8000/health: OK"
  else
    echo "!! web konteyneri tc-api ga ulana olmadi. TEST_CREATOR_URL ni tekshiring." >&2
    exit 1
  fi
else
  echo "   deploy/app_server/.env yo'q — tekshiruv o'tkazib yuborildi"
fi

echo ">> Tayyor: Test-creator $(git -C "$SRC" log -1 --format='%h %ad %s' --date=short)"
echo "   Oldingi versiya: ${OLD:0:7}  (ortga: TC_COMMIT_OVERRIDE=$OLD bash deploy/test-creator/update.sh)"
