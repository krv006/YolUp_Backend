# AI-home-checker — uy vazifasi AI tekshiruvi (alohida xizmat)

Uy vazifasini AI bilan tekshirish **bizning backend ichida EMAS**. Baholash (prompt'lar, fan profillari, modellar) —
RJalol'ning **AI-home-checker** xizmatida; bizda faqat integratsiya (`apps/homework/ai_client.py`): topshiriqni xizmat
kutadigan shaklga keltiradi, yuboradi va natijani olib keladi. Xizmat ishlamasa ham platforma ishlayveradi: uy vazifasi
o'qituvchiga qo'lda baholashga tushadi. **Yakuniy bahoni doim o'qituvchi tasdiqlaydi.**

- Repo: `RJalol/AI-home-checker-multi-model-qwen-gemini-` (`main`; serverda commit `1513b3c`, 2026-11-21 production-hardened versiya).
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

## Serverga o'rnatish (bir marta)

```bash
# 1. Kod (ommaviy repo, token kerak emas)
git clone https://github.com/RJalol/AI-home-checker-multi-model-qwen-gemini-.git /var/www/ai-home-checker
cd /var/www/ai-home-checker && git checkout 1513b3c
```

2. `/var/www/ai-home-checker/.env` (faqat serverda, `chmod 600`):

```
GEMINI_API_KEY=...            # shart: audioni faqat Gemini o'qiydi
CHECKER_OPENAI_API_KEY=...    # ixtiyoriy (zaxira daraja)
INTERNAL_API_KEY=...          # openssl rand -hex 24
WEBHOOK_SIGNING_SECRET=...    # openssl rand -hex 24  (INTERNAL_API_KEY dan BOSHQA bo'lishi shart)
CHECKER_DB_PASSWORD=...       # openssl rand -hex 24
# ixtiyoriy: QWEN_API_KEY, GLM_API_KEY, ANTHROPIC_API_KEY, FEEDBACK_LANGUAGE, CHECKER_MONTHLY_BUDGET_USD
```

```bash
# 3. Ishga tushirish
cd /var/www/edu_platform && docker compose -f deploy/ai-home-checker/docker-compose.ai.yml \
    --env-file /var/www/ai-home-checker/.env up -d --build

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
- Yangi versiya: `cd /var/www/ai-home-checker && git fetch && git checkout <commit>`, so'ng 3-qadamdagi buyruq.
- Zaxira nusxa: `checker_pgdata` volume (Postgres) — o'quvchi fayllari `checker_uploads` da, 90 kundan keyin avtomatik o'chadi.
- Xarajat: modellar narxi xizmatning o'z hisobida (`HWCHECKER_MONTHLY_BUDGET_USD` — ogohlantirish yozadi, baholashni to'xtatmaydi).

## Xavfsizlik

- Tashqi API `INTERNAL_API_KEY` va tashkilot kaliti bilan himoyalangan; port ochilmagan.
- Topshiriqlar (audio ham) Gemini/OpenAI (Google/OpenAI) ga yuboriladi: maktab ma'lumoti uchun **pullik (billing yoqilgan)** kalit ishlating.
