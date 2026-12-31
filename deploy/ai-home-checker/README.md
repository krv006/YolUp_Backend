# AI-home-checker — uy vazifasi AI tekshiruvi (alohida xizmat)

Uy vazifasini AI bilan tekshirish **bizning backend ichida EMAS**. Baholash (prompt'lar, fan profillari, modellar) —
RJalol'ning **AI-home-checker** xizmatida; bizda faqat integratsiya (`apps/homework/ai_client.py`): topshiriqni xizmat
kutadigan shaklga keltiradi, yuboradi va natijani olib keladi. Xizmat ishlamasa ham platforma ishlayveradi: uy vazifasi
o'qituvchiga qo'lda baholashga tushadi. **Yakuniy bahoni doim o'qituvchi tasdiqlaydi.**

- Repo: `RJalol/AI-home-checker-multi-model-qwen-gemini-` Versiya **`CHECKER_COMMIT`** faylida qotirilgan
  (hozir `28eeff4`, 2026-12-17: `561ed25` + tejash — Gemini router, Gemini band bo'lsa kutib qayta urinish,
  to'g'ri javobga qisqa izoh; RJalol repo'sida PR #12, merge bo'lgach merge commit'ga o'tkaziladi).
  **Eng arzon sozlama: Qwen (2026-12-29)** — `bash deploy/ai-home-checker/use_qwen.sh`, quyida "Qwen'ga o'tkazish".
  Undan oldingi sozlama (2026-12-17, serverdagi `.env`): `HWCHECKER_{EASY,MEDIUM,HARD}_PROVIDER=claude`,
  `_MODEL=claude-haiku-5-5`, `_THINKING=off`; `HWCHECKER_{MEDIUM_ALT,FALLBACK}_PROVIDER=gemini`
  (`gemini-3.5-flash-lite`, `off`); router Gemini. 20 o'quvchili sinovda ~$0.0043 / HW (Gemini asosiyda ~$0.0113).
  Serverda kod shu commit'da turadi; versiyani o'zgartirish faqat shu fayl orqali.
- Serverda: `/var/www/ai-home-checker` (kod + `.env`), compose: shu papkadagi `docker-compose.ai.yml`.
- Tashqariga port ochilmagan: xizmatga faqat backend ichki Docker tarmog'i orqali (`http://checker-api:8000`) murojaat qiladi.

## Qanday ishlaydi

| Holat | Xizmatga nima ketadi |
|---|---|
| Bitta fayl (PDF, rasm, Word, audio) | fayl o'zgarishsiz |
| Fayl yo'q, matn yozilgan (izoh maydoni yoki savolli vazifaning ochiq javoblari) | matn `.docx` ga yoziladi |
| Bir nechta rasm/PDF (doska sahifalari ham) | bitta PDFga yig'iladi (eng ko'pi 10 fayl / 40 sahifa) |
| Bir nechta Word/audio, juda uzun hujjat | AI'ga yuborilmaydi — o'qituvchi qo'lda baholaydi |

Bundan tashqari: vazifa sharti (`task_text`, vazifa bo'yicha bir marta saqlanadi), fan/ko'nikma, o'qituvchi ko'rsatmasi
(`extra_instructions`, 4000 belgigacha) va — o'zbekchadan boshqa bo'lsa — javob tili yuboriladi.
Natijani `manage.py sync_homework_ai` (cron, har daqiqa) olib keladi.

## Private repo: serverga deploy key (bir marta)

Repo endi **private** — server uni faqat o'qish huquqli SSH deploy key bilan oladi (shaxsiy token/parol emas):

```bash
ssh-keygen -t ed25519 -N "" -C "yolup-app-server" -f ~/.ssh/ai_checker_deploy
cat ~/.ssh/ai_checker_deploy.pub      # shu ochiq kalitni repo egasi qo'shadi:
                                      # GitHub -> repo -> Settings -> Deploy keys -> Add (Allow write access — O'CHIQ)
cat >> ~/.ssh/config <<'CFG'
Host github.com
  IdentityFile ~/.ssh/ai_checker_deploy
  IdentitiesOnly yes
CFG
# Avval https orqali clone qilingan bo'lsa — remote'ni SSH ga o'tkazish:
git -C /var/www/ai-home-checker remote set-url origin git@github.com:RJalol/AI-home-checker-multi-model-qwen-gemini-.git
```

## Serverga o'rnatish (bir marta)

```bash
# 1. Kod (private repo: avval yuqoridagi deploy key). update.sh papka bo'lmasa o'zi clone qiladi.
git clone git@github.com:RJalol/AI-home-checker-multi-model-qwen-gemini-.git /var/www/ai-home-checker
```

2. `/var/www/ai-home-checker/.env` (faqat serverda, `chmod 600`):

```
GEMINI_API_KEY=...            # shart: audioni faqat Gemini o'qiydi
CHECKER_OPENAI_API_KEY=...    # ixtiyoriy (zaxira daraja)
INTERNAL_API_KEY=...          # openssl rand -hex 24
WEBHOOK_SIGNING_SECRET=...    # openssl rand -hex 24  (INTERNAL_API_KEY dan BOSHQA bo'lishi shart)
CHECKER_DB_PASSWORD=...       # openssl rand -hex 24
# ixtiyoriy: QWEN_API_KEY, QWEN_BASE_URL (Qwen workspace, https://), GLM_API_KEY, ANTHROPIC_API_KEY, FEEDBACK_LANGUAGE
# xarajat (USD): CHECKER_DAILY_BUDGET_USD, CHECKER_MONTHLY_BUDGET_USD — 80%/100% da ogohlantirish;
#   CHECKER_BUDGET_HARD_STOP=1 — byudjet tugagach yangi baholash boshlanmaydi (vazifa o'qituvchiga qo'lda tushadi)
# faqat sinov: CHECKER_PRESET=openai (+ CHECKER_PRESET_MODEL, CHECKER_ALLOW_SAME_VENDOR_VERIFY=1)
```

### Ko'p modelli sozlash (daraja bo'yicha)

Har bir daraja (router, easy, medium, medium_alt, hard, hard_vision, audio, verification, verification_gemini,
verification_qwen, fallback) o'z provayderida ishlaydi. Kod o'zgarmaydi — `.env` ga yoziladi, compose uni to'liq oladi:

```
HWCHECKER_<DARAJA>_PROVIDER=gemini   # qwen | gemini | glm | claude | openai (_MODEL bilan birga)
HWCHECKER_<DARAJA>_MODEL=gemini-3.5-flash-lite
HWCHECKER_<DARAJA>_THINKING=off      # off | low | medium | high | max | <token> | default
```

#### Qwen'ga o'tkazish (eng arzon, 2026-12-29)

```bash
cd /var/www/edu_platform && bash deploy/ai-home-checker/use_qwen.sh
```

Easy, medium, hard — sinovdan o'tgan eng arzon Qwen varianti; router — `qwen3.7-flash`; shubhali natijaga ikkinchi fikr —
Claude `claude-haiku-5-5`. Audio, `hard_vision` va zaxira darajalar o'zgarmaydi. Skript variantlarni (`QWEN_VARIANTS`,
`model:fikrlash`) arzonidan boshlab 20 ta matnli va 4 ta suratli namunada sinaydi (`trial.py`, hammasi ~20 sentgacha),
birinchi yaxshisini `.env` ga yozadi (nusxa: `.env.bak-<vaqt>`), xizmat ko'tarilmasa eskisini qaytaradi.

**Serverda yoqilgan (2026-12-31): `qwen3.8-flash:off`.** O'lchov (25 savolli ish; 20 matnli va 4 suratli, kichik namuna):

| Variant | Matn: narx, topilgan xato, vaqt | Surat: narx, topilgan xato |
|---|---|---|
| Oldingi (Haiku + Gemini) | $0.0049, 79/80, 19 s | o'lchanmagan |
| `qwen3.7-flash:off` | $0.0007, 71/80, 37 s | $0.0012, 27/34, 17 savol tushib qolgan |
| `qwen3.7-flash:low` | $0.0017, 77/80, 58 s | $0.0014, 30/34 |
| `qwen3.7-flash:medium` | $0.0021, 80/80, 82 s | $0.0017, 32/34 |
| `qwen3.5-flash:off` | $0.0021, 72/80, 46 s | $0.0039, 33/34 |
| **`qwen3.8-flash:off`** | **$0.0026, 77/80, 32 s** | **$0.0029, 34/34** |

`QWEN_API_KEY` va `QWEN_BASE_URL` `.env` da bo'lishi kerak; topshiriqlar Alibaba Cloud'ga ham yuboriladi.

Eski sxema (2026-12-13): router/easy/medium — Gemini `gemini-3.5-flash-lite`; hard — GLM `glm-5.2`;
rasm va audio — Gemini `gemini-3.6-flash`; ikkinchi fikr — Claude `claude-haiku-5-5`, keyin Gemini; zaxira — OpenAI `gpt-5.4-mini`
(`gpt-5-mini` OpenAI'da o'chirilgan, uni qo'ymang). Daraja ishlamasa keyingisiga, oxirida zaxiraga o'tadi.

Kalitlarni tekshirish (har daraja uchun bitta kichik so'rov, kalit chiqmaydi) — modelni almashtirgandan keyin albatta:
`docker compose ... up -d`, so'ng konteyner ichida `registry.resolve_tier_config(tier)` bo'yicha "Say OK" so'rovi.

```bash
# 3. Ishga tushirish (kodni CHECKER_COMMIT ga o'tkazadi, quradi, sog'lomligini va backend ulanishini tekshiradi)
cd /var/www/edu_platform && bash deploy/ai-home-checker/update.sh

# 4. Tashkilotni ro'yxatdan o'tkazish (bir marta; javobdagi `api_key` (hwck_...) faqat bir marta ko'rsatiladi)
docker compose -f deploy/ai-home-checker/docker-compose.ai.yml --env-file /var/www/ai-home-checker/.env exec -T checker-api python -c "
import os, json, urllib.request as u
req = u.Request('http://localhost:8000/organizations', data=json.dumps({'name': 'YolUp'}).encode(),
                headers={'Content-Type': 'application/json', 'X-Internal-Api-Key': os.environ['INTERNAL_API_KEY']})
print(json.load(u.urlopen(req))['api_key'])"
```

5. Backend `.env` (`/var/www/edu_platform/deploy/app_server/.env`):

```
HOMEWORK_AI_URL=http://checker-api:8000
HOMEWORK_AI_INTERNAL_KEY=<xizmat .env dagi INTERNAL_API_KEY>
HOMEWORK_AI_ORG_KEY=<4-qadamdagi hwck_... kaliti>
```

```bash
cd /var/www/edu_platform/deploy/app_server && docker compose up -d --force-recreate web ws cron
```

`HOMEWORK_AI_URL` bo'sh bo'lsa AI o'chiq: hamma uy vazifasi o'qituvchiga qo'lda baholashga tushadi.

## Kundalik

- Holat: `docker compose -f deploy/ai-home-checker/docker-compose.ai.yml --env-file /var/www/ai-home-checker/.env ps`
- Xato bo'lsa: `... logs checker-worker --tail 50`
- Yangi versiya: `CHECKER_COMMIT` ga yangi commit yoziladi va commit qilinadi; serverda `git pull`, so'ng
  `bash deploy/ai-home-checker/update.sh`. Serverdagi kod papkasida qo'lda o'zgarish bo'lsa skript to'xtaydi.
- Ortga qaytish: skript oxirida oldingi commit chiqadi — `CHECKER_COMMIT_OVERRIDE=<commit> bash deploy/ai-home-checker/update.sh`.
- Zaxira nusxa: `checker_pgdata` volume (Postgres) — o'quvchi fayllari `checker_uploads` da, 90 kundan keyin avtomatik o'chadi.
- Haqiqiy narx (har vazifa va o'rtacha): `bash deploy/ai-home-checker/cost.sh [soat]`.
- AI sarf logi: `checker_training` volume'dagi `token_usage_log.jsonl` (har chaqiruv: model, token, taxminiy narx, vaqt).
  Olish: `docker exec ai_checker-checker-worker-1 cat /app/training_data/token_usage_log.jsonl > token_usage_log.jsonl`.
- Xarajat: modellar narxi xizmatning o'z hisobida (`CHECKER_*_BUDGET_USD` — ogohlantirish; `CHECKER_BUDGET_HARD_STOP=1` bo'lsa limitda to'xtaydi).

## Xavfsizlik

- Provayder kalitlari faqat serverdagi `.env` da turadi — hech qachon repo'ga (xizmatning o'z repo'siga ham) yozilmaydi.
- Tashqi API `INTERNAL_API_KEY` va tashkilot kaliti bilan himoyalangan; port ochilmagan.
- Topshiriqlar sozlangan provayderlarga (Google, Anthropic, OpenAI, Qwen yoqilgan bo'lsa Alibaba) yuboriladi, audio faqat Google'ga: maktab ma'lumoti uchun **pullik (billing yoqilgan)** kalit ishlating.
