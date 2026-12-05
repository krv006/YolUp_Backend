# Hujjatni yangilash qoidasi

## Qachon

Backenddagi **har bir ishdan keyin**, agar API, WebSocket yoki mijoz ko'radigan xatti-harakat o'zgarsa, quyidagi ikki ish birga qilinadi: funksiya hujjati va changelog.

Mijozga ta'sir qilmaydigan ish (refaktoring, test, infratuzilma) uchun yozuv shart emas.

## 1. Funksiya hujjati: har funksiyaga alohida fayl

Hamma narsani bitta faylga yig'ish mumkin emas.

| Nima bo'ldi | Nima qilinadi |
|---|---|
| Yangi funksiya | `api/<modul>/<funksiya>.md` **yangi fayli** ochiladi; modul `README.md` indeksiga qator qo'shiladi |
| Mavjud funksiya o'zgardi (yangi endpoint, maydon, xato, qoida) | Shu funksiyaning **o'z fayli** yangilanadi |
| Yangi modul | `api/<modul>/` papkasi, uning `README.md` indeksi; bosh [README.md](README.md) jadvaliga qator |
| Funksiya o'chirildi | Fayli o'chiriladi, indekslardan va havolalardan olib tashlanadi; changelogda **Buzuvchi o'zgarish** |
| WebSocket o'zgardi | `websocket/<kanal>.md` yangilanadi; yangi kanalga yangi fayl |
| Umumiy qoida o'zgardi | `umumiy/<mavzu>.md` yangilanadi; yangi mavzuga yangi fayl |

"Funksiya" deganda foydalanuvchi uchun bitta yaxlit imkoniyat tushuniladi (masalan kirish, seanslar, vazifani topshirish, reaksiyalar), har bir HTTP method emas.

Fayl nomi kichik lotin harflarida, so'zlar `-` bilan, apostrofsiz (`oqituvchi-baholari.md`).

### Funksiya fayli shabloni

Har bir fayl o'zi yetarli bo'lsin.

```markdown
# Funksiya nomi

Bir-ikki gapli tavsif.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| <METHOD> | `/api/v1/<modul>/...` | `ruxsat.kaliti` | `{maydon, ixtiyoriy?}` -> `201` |

## Maydonlar

So'rov va javob maydonlari, qoidalar.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | ... |

## Bog'liq hujjatlar

- [Modul indeksi](README.md)
```

Endpoint jadvalidagi ustunlar tartibi (method, yo'l backtick ichida) saqlanadi.

## 2. Changelog: har yozuvga alohida fayl

1. `changelog/YYYY-MM-DD-qisqa-nom.md` **yangi fayli** ochiladi.
2. [CHANGELOG.md](CHANGELOG.md) indeksining tepasiga (jadval sarlavhasidan keyin) **bitta qator** qo'shiladi: sana, sarlavha, holat, havola.
3. Avval yozilgan yozuvning holati o'zgarsa (`main` ga tushdi, deploy qilindi), yozuv faylidagi **Holat** qatori **va** indeksdagi holat birga yangilanadi. Funksiya faylida "hali `main` ga tushmagan" degan belgi bo'lsa, u ham olib tashlanadi.

Eski yozuv fayliga yangi ish qo'shib yozilmaydi.

### Yozuvda nima bo'lishi shart

| Maydon | Mazmuni |
|---|---|
| Sana | `YYYY-MM-DD` |
| Holat | `hali main'da emas` (commit qilinmagan va deploy qilinmagan), `main` (productionga chiqqani tasdiqlanmagan) yoki `deploy qilingan` (sanasi bilan) |
| Nima o'zgardi | Mijoz nuqtai nazaridan, qisqa |
| Endpointlar | Method va yo'l, yoki WebSocket kanali va hodisa turi |
| So'rov va javob farqi | Yangi, o'chirilgan yoki o'zgargan maydonlar, holat kodlari, xato matnlari; farq bo'lmasa "yo'q" |
| Frontend nima qiladi | Aniq vazifa; kerak bo'lmasa "hech narsa". Eski mijoz buziladigan o'zgarish bo'lsa **Buzuvchi o'zgarish** deb belgilang |

### Yozuv shabloni

```markdown
# YYYY-MM-DD: qisqa sarlavha

**Holat: hali main'da emas | main | deploy qilingan (YYYY-MM-DD).**

## 1. O'zgarish nomi

**Endpointlar:** `POST /api/v1/...`

**Nima o'zgardi:** ...

**So'rov/javob farqi:** ... (JSON misol kerak bo'lsa)

**Frontend nima qiladi:** ...

## Tegishli hujjatlar

- [Funksiya nomi](../api/<modul>/<funksiya>.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
```

Indeks qatori:

```markdown
| YYYY-MM-DD | Qisqa sarlavha | hali main'da emas | [ochish](changelog/YYYY-MM-DD-qisqa-nom.md) |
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
