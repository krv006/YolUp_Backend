#!/usr/bin/env bash
# Haqiqiy uy vazifalari tekshiruvi qancha turganini ko'rsatadi (faqat o'qiydi). APP serverda:
#   cd /var/www/edu_platform && bash deploy/ai-home-checker/cost.sh        # oxirgi 24 soat
#   ... cost.sh 2                                                          # oxirgi 2 soat
# Manba: checker'ning o'z sarf logi (har model chaqiruvi: token, narx, vaqt). O'quvchi ismi va javobi chiqmaydi.
set -euo pipefail
cd "$(dirname "$0")/../.."
SRC="${CHECKER_SRC:-/var/www/ai-home-checker}"
HOURS="${1:-24}"
docker compose -f deploy/ai-home-checker/docker-compose.ai.yml --env-file "$SRC/.env" exec -T -e HOURS="$HOURS" checker-worker python - <<'E'
import json, os
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import TOKEN_USAGE_LOG
from db import Submission, session_scope

hours = float(os.environ["HOURS"]); since = datetime.now(timezone.utc) - timedelta(hours=hours); tz = timezone(timedelta(hours=5))
runs = OrderedDict()  # bitta tekshiruv = bir ishning bir paytdagi chaqiruvlari (qayta tekshirish alohida qator)
for line in open(TOKEN_USAGE_LOG, encoding="utf-8") if Path(TOKEN_USAGE_LOG).exists() else ():
    try: r = json.loads(line); at = datetime.fromisoformat(r["timestamp"])
    except (ValueError, KeyError): continue
    if at >= since and r.get("submission_id"): runs.setdefault((r["submission_id"], r["timestamp"]), []).append(r)
if not runs: raise SystemExit(f"Oxirgi {hours:g} soatda AI tekshirgan vazifa yo'q (bir xil fayl qayta yuborilsa ham yozilmaydi: keshdan olinadi).")
info = {}
with session_scope() as db:
    for s in db.query(Submission).filter(Submission.id.in_({k[0] for k in runs})):
        q = (s.ai_result or {}).get("questions") or []
        ext = Path(s.input_file_path or "").suffix.lower().lstrip(".") or "?"
        info[str(s.id)] = (len(q), ext, (s.ai_result or {}).get("overall_score"))
print(f"{'vaqt':<12}{'savol':>6}{'fayl':>6}{'ball':>6}{'narx $':>10}{'soniya':>8}  modellar")
costs = {}
for (sid, at), calls in runs.items():
    n, ext, score = info.get(sid, (0, "?", None)); cost = sum(c.get("estimated_cost_usd") or 0 for c in calls)
    costs.setdefault(n, []).append(cost)
    print(f"{datetime.fromisoformat(at).astimezone(tz):%d.%m %H:%M} {n:>6}{ext:>6}{'-' if score is None else score:>6}{cost:>10.5f}{sum(c.get('latency_ms') or 0 for c in calls) / 1000:>8.0f}  "
          + ", ".join(f"{c['model_name']} ({c['input_tokens']}+{c['output_tokens']})" for c in calls))
def total(name, xs): print(f"{name}: {len(xs)} ta tekshiruv, o'rtacha ${sum(xs) / len(xs):.4f} (eng arzon ${min(xs):.4f}, eng qimmat ${max(xs):.4f}) | 12 600 ta: ${sum(xs) / len(xs) * 12600:.0f}")
print()
total("HAMMASI", [c for xs in costs.values() for c in xs])
if 25 in costs: total("25 SAVOLLI", costs[25])
E
