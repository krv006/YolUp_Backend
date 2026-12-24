# 2026-12-23: yana bir nechta matn chegarasi, yarim emoji va eksport fayllari

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Uzun matn qirqilmaydi

**Endpointlar:** doska, savollar banki, AI test, uy vazifasi, spam shikoyati, darsni yakunlash, sertifikat, material, imtihon shabloni

**Nima o'zgardi:** bu maydonlarda uzun matn ilgari jim qirqilardi, endi saqlanmaydi va sababi aytiladi.

**So'rov/javob farqi:** chegaradan uzun matn `400`, sabab `details.<maydon>` da. **Buzuvchi o'zgarish.**

| Maydon | Qayerda | Ko'pi bilan |
|---|---|---|
| matn va formula / kod bloki | doskadagi yozuv (`details.stroke`) | 2000 / 6000 |
| `title` | doska varag'i | 120 |
| `title`, `topic` | savollar bankidan test | 200 |
| `exam_name` | AI test | 120 |
| `comment` | uy vazifasi qoralamasi | 10 000 |
| `grade` | uy vazifasi bahosi yozuvi | 40 |
| `comment` | spam shikoyati | 1000 |
| `recording_title` | darsni yakunlash | 200 |
| `reason` | sertifikatni rad etish | 1000 |
| `title` | material | 200 |
| `title` / `group` | imtihon shabloni bandi (`details.items`) | 200 / 50 |

`recording_title` xato bo'lsa dars yakunlanmaydi: matnni qisqartirib qayta yuboring.

**Frontend nima qiladi:** shu maydonlarga `maxLength` qo'ying, `400` da foydalanuvchi yozgan matnni o'chirmang.

## 2. Yarim emoji va boshqaruv belgilari

**Endpointlar:** matn qabul qiladigan hamma endpoint va WebSocket

**Nima o'zgardi:** matnni kesganda emojining yarmi qolib ketsa, so'rov endi xato bermaydi: yarim belgi olib tashlanadi, qolgan matn saqlanadi.

**So'rov/javob farqi:** ilgari umumiy server xatosi, endi odatdagi javob.

**Frontend nima qiladi:** matnni `slice` bilan kesmang, emoji ikkiga bo'linadi. Ism bosh harfini `Array.from(name)[0]` bilan oling: hozir emojili ismda avatar o'rnida buzuq belgi chiqadi.

## 3. Eksport fayllari

**Endpointlar:** `GET /api/v1/quizzes/<id>/export/`, `GET /api/v1/quizzes/<id>/attempts/export/`

**Nima o'zgardi:** savolda ko'rinmas boshqaruv belgisi bo'lsa ham fayl ochiladi. `=`, `+`, `-`, `@` bilan boshlangan matn natijalar jadvalida formula emas, matn bo'lib ko'rinadi.

**Frontend nima qiladi:** hech narsa.

## 4. Juda qisqa telefon raqami

**Endpointlar:** `POST /api/v1/auth/register/phone/request/` va telefon kodini so'raydigan boshqa endpointlar

**Nima o'zgardi:** SMS yuborib bo'lmaydigan qisqa raqamga `502` o'rniga `400`, sabab `details.phone` da.

**Frontend nima qiladi:** xabarni telefon maydoni ostida ko'rsating.

## Tegishli hujjatlar

- [Qiymat chegaralari](../umumiy/qiymat-chegaralari.md)
- [Xato formati](../umumiy/xato-formati.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
