# Hujjatni yangilash qoidasi

## Qachon

Backenddagi **har bir ishdan keyin**, agar API, WebSocket yoki mijoz ko'radigan xatti-harakat o'zgarsa:

1. `CHANGELOG.md` ning tepasiga (sarlavhadan keyin) sanali yozuv qo'shiladi.
2. Tegishli hujjat (`api/*.md`, `UMUMIY.md`, `WEBSOCKET.md`) yangilanadi.
3. Avval yozilgan yozuvning holati o'zgarsa (`main` ga tushdi, deploy qilindi), o'sha yozuvdagi **Holat** qatori yangilanadi.

Mijozga ta'sir qilmaydigan ish (refaktoring, test, infratuzilma) uchun yozuv shart emas.

## Yozuvda nima bo'lishi shart

| Maydon | Mazmuni |
|---|---|
| Sana | `YYYY-MM-DD` |
| Holat | `hali main'da emas` (commit qilinmagan va deploy qilinmagan), `main` (productionga chiqqani tasdiqlanmagan) yoki `deploy qilingan` (sanasi bilan) |
| Nima o'zgardi | Mijoz nuqtai nazaridan, qisqa |
| Endpointlar | Method va yo'l, yoki WebSocket kanali va hodisa turi |
| So'rov va javob farqi | Yangi, o'chirilgan yoki o'zgargan maydonlar, holat kodlari, xato matnlari; farq bo'lmasa "yo'q" |
| Frontend nima qiladi | Aniq vazifa; kerak bo'lmasa "hech narsa". Eski mijoz buziladigan o'zgarish bo'lsa **Buzuvchi o'zgarish** deb belgilang |

## Shablon

```markdown
## YYYY-MM-DD: qisqa sarlavha

**Holat: hali main'da emas | main | deploy qilingan (YYYY-MM-DD).**

### 1. O'zgarish nomi

**Endpointlar:** `POST /api/v1/...`

**Nima o'zgardi:** ...

**So'rov/javob farqi:** ... (JSON misol kerak bo'lsa)

**Frontend nima qiladi:** ...
```

## Nima yozilmaydi

Bu branchni backend jamoasidan tashqaridagilar o'qiydi. Quyidagilar yozilmaydi:

- parollar, kalitlar, tokenlar, maxfiy sozlamalar (demo parollar ham);
- server manzillari, IP, deploy va infratuzilma tafsilotlari, muhit o'zgaruvchilari qiymatlari;
- shaxsiy ismlar va email manzillar;
- xavfsizlik kamchiliklari va xatolarning ichki tafsiloti (faqat mijoz uchun yangi qoida yoziladi);
- kod va ichki hujjatlardan ko'chirilgan katta bo'laklar.

Manzil o'rniga `<API_DOMENI>` yoziladi.

## Branch bilan ishlash

- Bu orphan branch: faqat hujjatlar. `main` ga merge qilinmaydi.
- Ishchi papkada branch almashtirilmaydi, alohida worktree ishlatiladi:

```bash
git worktree add ../yolup-api-docs api-docs
# hujjatni tahrirlang
git -C ../yolup-api-docs add -A
git -C ../yolup-api-docs commit -m "docs(api): ..."
git worktree remove ../yolup-api-docs
```

- Commit xabari o'zbek tilida, `docs(api): ...` uslubida.
- Push backend jamoasi tasdig'i bilan qilinadi.
