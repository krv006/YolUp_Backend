"""AI-home-checker sozlamasini yoqishdan oldingi sinov (`use_qwen.sh` ishlatadi): xatosi oldindan ma'lum 20 ta matnli va
4 ta suratli matematika ishi checker'ning o'z routeri orqali tekshiriladi. `run` natijalarni chiqaradi (pullik so'rovlar),
`report <fayl>` narx va aniqlikni hisoblaydi: chiqish kodi 0 (yaxshi) yoki 3 (yaramaydi)."""

import json, os, random, sys, tempfile, time, zipfile, urllib.request as u, urllib.error as ue
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.sax.saxutils import escape
rng = random.Random(140)
Q = [
    ("3x + 5 = 20 tenglamani yeching.", "3x = 15", "x = 5", "x = 25/3"),
    ("2x - 7 = 11 tenglamani yeching.", "2x = 18", "x = 9", "x = 2"),
    ("Katetlari 6 va 8 bo'lgan to'g'ri burchakli uchburchakning gipotenuzasini toping.", "c^2 = 36 + 64 = 100", "c = 10", "c = 14"),
    ("15 ning 40% ini toping.", "15 * 0.4", "6", "60"),
    ("(2^3)^2 ni hisoblang.", "2^(3*2) = 2^6", "64", "32"),
    ("Radiusi 7 sm bo'lgan aylana uzunligini toping (pi = 3.14).", "C = 2 * 3.14 * 7", "43.96 sm", "21.98 sm"),
    ("Tomoni 9 sm bo'lgan kvadrat yuzini toping.", "S = 9 * 9", "81 sm^2", "36 sm^2"),
    ("3/4 + 1/6 ni hisoblang.", "9/12 + 2/12", "11/12", "4/10"),
    ("x^2 - 9 = 0 tenglamani yeching.", "x^2 = 9", "x = 3 yoki x = -3", "x = 3"),
    ("1 dan 10 gacha bo'lgan natural sonlar yig'indisini toping.", "10 * 11 / 2", "55", "45"),
    ("Uchburchak burchaklari 50 va 60 gradus. Uchinchi burchakni toping.", "180 - 50 - 60", "70 gradus", "80 gradus"),
    ("0.25 * 0.4 ni hisoblang.", "25 * 4 = 100, 3 xona", "0.1", "1"),
    ("sqrt(144) ni toping.", "12 * 12 = 144", "12", "14"),
    ("5! (5 faktorial) ni hisoblang.", "1 * 2 * 3 * 4 * 5", "120", "25"),
    ("Mashina 3 soatda 180 km yurdi. Tezligini toping.", "v = 180 / 3", "60 km/soat", "540 km/soat"),
    ("Kub qirrasi 4 sm. Hajmini toping.", "V = 4^3", "64 sm^3", "48 sm^3"),
    ("Arifmetik progressiya: a1 = 3, d = 4. a10 ni toping.", "a10 = 3 + 9 * 4", "39", "43"),
    ("2x + 3y = 12 va x = 3 bo'lsa, y ni toping.", "6 + 3y = 12, 3y = 6", "y = 2", "y = 3"),
    ("Tovar narxi 200 000 so'm, 15% chegirma. Yangi narx?", "200 000 * 0.85", "170 000 so'm", "185 000 so'm"),
    ("log2(32) ni hisoblang.", "2^5 = 32", "5", "16"),
    ("Asoslari 6 va 10, balandligi 5 bo'lgan trapetsiya yuzini toping.", "S = (6 + 10) / 2 * 5", "40", "80"),
    ("(-3) * (-4) + (-5) ni hisoblang.", "12 - 5", "7", "-17"),
    ("x/5 = 7 tenglamani yeching.", "x = 7 * 5", "x = 35", "x = 7/5"),
    ("EKUB(18, 24) ni toping.", "18 = 2*3^2, 24 = 2^3*3", "6", "72"),
    ("sin(30 gradus) ning qiymatini toping.", "jadvaldan", "1/2", "sqrt(3)/2"),
]
TASK = "Matematika uy vazifasi. Har bir savolni yeching, yechimingizni yozing.\n" + "\n".join(f"{i + 1}) {x[0]}" for i, x in enumerate(Q))
def answer(wrong):
    out = []
    for n, (_, work, right, bad) in enumerate(Q, 1):
        if n in wrong: out.append(f"{n}) {bad}" if rng.random() < 0.5 else f"{n}) {work}, javob: {bad}")
        else: out.append(f"{n}) {work}, javob: {right}" if rng.random() < 0.7 else f"{n}) {right}")
    return out
ST = []
for _ in range(20):
    w = set(rng.sample(range(1, 26), rng.choice([0, 0, 1, 1, 2, 2, 3, 3, 4, 5, 6, 8, 10])))
    ST.append((w, answer(w)))
def docx(path, lines):
    ct = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    rel = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    body = "".join(f'<w:p><w:r><w:t xml:space="preserve">{escape(l)}</w:t></w:r></w:p>' for l in lines)
    doc = f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct); z.writestr("_rels/.rels", rel); z.writestr("word/document.xml", doc)
def photo(path, lines):
    """Telefonda olingan suratga o'xshash: yozuv biroz qiyshaygan, past sifatli JPEG."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(size=26)
    im = Image.new("RGB", (1100, 60 + 46 * len(lines)), (238, 235, 226)); dr = ImageDraw.Draw(im)
    for k, l in enumerate(lines): dr.text((40, 30 + 46 * k), l, fill=(30, 40, 110), font=font)
    im.rotate(1.5, expand=True, fillcolor=(200, 198, 190)).save(path, quality=70)
PHOTOS = 4  # birinchi 4 ish surat ko'rinishida ham tekshiriladi
def run():
    sys.path.insert(0, "/src")
    from prompts import build_user_prompt
    from hwchecker.router.grading_router import GradingRouter
    router = GradingRouter(enable_cache=False); d = Path(tempfile.mkdtemp())
    def one(i):
        src = i % len(ST); is_photo = i >= len(ST)
        p = d / (f"{i}.jpg" if is_photo else f"{i}.docx"); (photo if is_photo else docx)(p, ST[src][1]); t = time.time()
        try:
            o = router.grade({"subject_id": "math", "skill": None, "content": {"file_path": p, "user_prompt": build_user_prompt("", task_text=TASK, answer_key="")}})
            return {"i": src, "photo": is_photo, "ok": True, "s": time.time() - t, "q": [[x.get("question_number"), x.get("score"), bool(x.get("mistakes"))] for x in o.get("questions") or []],
                    "c": [[c.get("model") or c.get("model_name"), c.get("input_tokens") or 0, c.get("output_tokens") or 0] for c in (o.get("usage") or {}).get("calls") or []]}
        except Exception as e: return {"i": src, "photo": is_photo, "ok": False, "e": type(e).__name__}
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(one, range(len(ST) + PHOTOS)): print("RES " + json.dumps(r), flush=True)
PR = {"qwen3.7-flash": (.03, .13), "qwen3.5-flash": (.1, .4), "qwen3.8-flash": (.15, .47), "haiku-5-5": (.1, .5), "gemini-3.5-flash-lite": (.3, 2.5), "gemini-3.6-flash": (.75, 3.75)}
def report():
    rows = [json.loads(l[4:]) for l in open(sys.argv[2]) if l.startswith("RES ")]
    bad = check("MATN", [r for r in rows if not r["photo"]], len(ST)) + check("SURAT", [r for r in rows if r["photo"]], PHOTOS)
    print("XULOSA:", "yaramaydi: " + "; ".join(bad) if bad else "yaxshi"); sys.exit(3 if bad else 0)
def check(title, rows, need):
    ok = [r for r in rows if r["ok"]]
    print(f"== {title}: {len(ok)}/{need} tekshirildi")
    if not ok: return [f"{title}: hech biri tekshirilmadi"]
    cost = 0; m = {}; tp = fn = fp = zero = miss = 0; lost = {}
    for r in ok:
        for name, i, o in r["c"]:
            p = next((v for k, v in PR.items() if k in str(name)), None)
            if p is None: print("  DIQQAT, narxi noma'lum model (hisobga kirmadi):", name); p = (0, 0)
            c = (i * p[0] + o * p[1]) / 1e6; cost += c; a = m.setdefault(str(name), [0, 0]); a[0] += 1; a[1] += c
        w = ST[r["i"]][0]; fl = {n for n, s, b in r["q"] if b or (s is not None and s < 100)}; z = {n for n, s, b in r["q"] if s is not None and s < 60}
        for n in w - fl: lost[n] = lost.get(n, 0) + 1
        tp += len(w & fl); fn += len(w - fl); fp += len(fl - w); zero += len(z - w); miss += len(set(range(1, 26)) - {x[0] for x in r["q"]})
    one = cost / len(ok); right = 25 * len(ok) - tp - fn
    print(f"  1 ta vazifa (25 savol): ${one:.4f} | 12 600 ta: ${one * 12600:.0f} | median vaqt: {sorted(r['s'] for r in ok)[len(ok) // 2]:.0f} s")
    for k, a in m.items(): print(f"  {k}: {a[0]} chaqiruv, ${a[1]:.4f}")
    print(f"  topilgan xatolar: {tp}/{tp + fn} | to'g'ri javobdan ball ayirilgan: {fp}/{right} | to'g'ri javob xato deyilgan: {zero}/{right} | natijada yo'q savollar: {miss}")
    if lost: print("  topilmagan xatolar (savol: necha marta):", ", ".join(f"{n}: {c}" for n, c in sorted(lost.items())))
    bad = []
    if len(ok) < need: bad.append("hamma ish tekshirilmadi")
    if sum(any("qwen" in str(c[0]) for c in r["c"]) for r in ok) < len(ok): bad.append("ba'zi ishlarni Qwen tekshirmadi")
    if tp < 0.95 * (tp + fn): bad.append("xatolarning 5% dan ko'pi topilmadi")
    if zero > max(2, 0.015 * right): bad.append("to'g'ri javoblarni xato deyapti")
    if fp > 0.15 * right: bad.append("to'g'ri javoblardan ko'p ball ayiryapti")
    if miss: bad.append("ba'zi savollar natijada yo'q")
    return [f"{title}: {b}" for b in bad]
if __name__ == "__main__":
    {"run": run, "report": report}[sys.argv[1]]()
