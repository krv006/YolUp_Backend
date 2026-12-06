# Tashkilotchi: boshqaruvni o'quvchiga topshirish

O'qituvchi jonli darsdan chiqib ketayotganda boshqaruvni guruhdagi o'quvchiga topshirishi mumkin. Tanlangan o'quvchi
(tashkilotchi) xonada o'qituvchi huquqlarini oladi. O'qituvchi qaytib kirganda huquqlarni qaytarib oladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/host/transfer/` | faqat guruh o'qituvchisi | `{lesson_id, student_id}` -> `{host: {id, name}}` |
| POST | `/api/v1/live/host/reclaim/` | faqat guruh o'qituvchisi | `{lesson_id}` -> `{host: null}` |

- `transfer` faqat jonli (`live`) darsda ishlaydi. Boshqa tashkilotchi bo'lsa, yangisi bilan almashtiriladi va eskisi oddiy
  o'quvchi huquqlariga qaytadi.
- `reclaim` takror chaqirilsa ham xato bermaydi (`{host: null}`).
- Dars yakunlanganda tashkilotchi avtomatik bekor bo'ladi. Tashkilotchi darsdan chetlatilsa ham bekor bo'ladi.

## Tashkilotchi nima qila oladi

- O'zi mikrofon, kamera va ekranni so'rovsiz yoqadi.
- Boshqalarga mikrofon, kamera va ekran ruxsatini beradi yoki rad etadi.
- Hammani yoki bitta o'quvchini ovozsiz qiladi va kamerasini o'chiradi.
- Ochiq mikrofon va kamera rejimini almashtiradi (`PATCH .../media-mode/`).
- Signallarni ko'radi (`.../signals/`), darsga taklif qiladi, chetlatadi va qaytaradi.
- Doskada o'qituvchi kabi ishlaydi: sahifa qo'shadi, nomini o'zgartiradi, joriy sahifani belgilaydi, chizish ruxsatini beradi
  yoki oladi.

Tashkilotchi qila olmaydigan amallar (faqat o'qituvchi):

- darsni yakunlash;
- boshqaruvni boshqa o'quvchiga topshirish yoki qaytarib olish;
- doskani chatga PDF qilib yuborish.

"Hammani ovozsiz qilish" o'qituvchiga ham, tashkilotchiga ham tegmaydi.

## Token javobidagi yangi maydonlar

`POST /api/v1/live/token/` javobiga ikkita maydon qo'shildi:

| Maydon | Turi | Ma'nosi |
|---|---|---|
| `host` | `{id, name}` yoki `null` | Boshqaruv topshirilgan o'quvchi. `null` — boshqaruv o'qituvchida. |
| `is_host` | bool | Siz xonani boshqarasizmi: o'qituvchi yoki tashkilotchi bo'lsangiz `true`. |

Tashkilotchining tokenida mikrofon, kamera va ekran ruxsati darhol bor. Xona administratori (`roomAdmin`) huquqi faqat
o'qituvchida qoladi.

## Real vaqt hodisasi

Doska ulanishiga (`ws/board/<lesson_id>/`) hammaga keladi:

```json
{"type": "host_changed", "host": {"id": "<uuid>", "name": "Ali Valiyev"}}
```

`host: null` — boshqaruv o'qituvchiga qaytdi. Tashkilotchi o'zgarganda LiveKit ruxsatlari ham shu zahoti yangilanadi.
Ishtirokchi o'sha paytda xonada bo'lmasa, keyingi tokenida to'g'ri ruxsatni oladi.

## Frontend oqimi

1. O'qituvchi "Darsni yakunlaysizmi?" oynasida "Boshqaruvni topshirib chiqish"ni tanlaydi. Xonadagi o'quvchilardan birini
   tanlaydi. Shundan keyin tasdiqlash so'raladi: «Boshqaruvni <ism>ga topshirib chiqmoqchimisiz?». Tasdiqlansa, avval
   `host/transfer/` chaqiriladi, keyin `leave/`.
2. Hammaga `host_changed` keladi. Tashkilotchi interfeysida o'qituvchi boshqaruv tugmalari ochiladi (`host.id === me.id`).
3. O'qituvchi qaytib kirganda token javobida `host` `null` bo'lmasa, oyna chiqadi: «<ism>dan barcha huquqlarni qaytarib
   olasizmi?». "Ha" bosilsa `host/reclaim/` chaqiriladi. "Yo'q" bosilsa, boshqaruv tashkilotchida qoladi; o'qituvchi keyin
   ham qaytarib olishi mumkin.
4. `host_changed` (`host: null`) kelganda sobiq tashkilotchi interfeysi oddiy o'quvchi holatiga qaytadi. Uning
   mikrofon va kamera ruxsatlari olinadi (ochiq rejim yoqilgan bo'lsa, o'sha rejim manbalari qoladi).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Dars jonli emas; o'quvchi guruhda yo'q (tasdiqlangan a'zo emas); o'quvchi darsdan chetlatilgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Guruh o'qituvchisi emas (tashkilotchi ham topshira yoki qaytarib ola olmaydi) |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Darsga ulanish](darsga-ulanish.md)
- [Mikrofon, kamera va ekran ruxsati](media-sorovlari.md)
- [Darsga taklif va chetlatish](taklif-va-chetlatish.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Modul indeksi](README.md)
