# 2026-12-24: darsga qayta kirish, "REC" belgisi, web push

**Holat: deploy qilingan (2026-12-24).**

## 1. "REC" belgisi o'zi o'chadi

**Endpoint:** `GET /api/v1/lessons/`, `GET /api/v1/lessons/<id>/`

**Nima o'zgardi:** yozuv to'xtatilib yakunlanmasa (ekran ulashish o'chdi, ilovadan chiqildi) `recording_active` `true` bo'lib qolar edi. Endi oxirgi bo'lakdan 5 daqiqa o'tgach `false`.

**Frontend nima qiladi:** belgini faqat `recording_active` bo'yicha ko'rsating. To'xtatganda `recording/.../finalize/` chaqiring.

## 2. Darsga qayta kirgan o'quvchining davomati

**Nima o'zgardi:** chiqib qaytgan o'quvchi "chiqib ketgan" bo'lib qolmaydi.

**Frontend nima qiladi:** qayta kirishda `POST /live/token/` yuboring. Qurilma holati hisobotini faqat xonada turganda yuboring va chiqqach to'xtating.

## 3. Diqqat tekshiruvlari soni

**Nima o'zgardi:** `attention_total` hali so'ralmagan tekshiruvlarni sanamaydi ("0/3" o'rniga haqiqiy son).

**Frontend nima qiladi:** hech narsa.

## 4. Yangi maydonlar

| Maydon | Qayerda | Ma'nosi |
|---|---|---|
| `began_at` | dars obyekti | dars haqiqatda boshlangan vaqt, boshlanmaganida `null` |
| `incomplete` | `GET /lessons/<id>/recording/` | yozuvning bir qismi yetib kelmagan |

**Frontend nima qiladi:** dars taymerini `began_at` dan sanang; `incomplete` bo'lsa "yozuv to'liq emas" deb ko'rsating.

## 5. Web push tuzatildi

**Nima o‘zgardi:** brauzer bildirishnomalari (web push) yuborilmayotgan edi, endi yuboriladi.

**Frontend nima qiladi:** hech narsa (obunalar o'zgarmaydi).

## Tegishli hujjatlar

- [Darslar](../api/lessons/darslar.md)
- [Davomat](../api/lessons/davomat.md)
- [Yozuvni ko'rish](../api/lessons/yozuvni-korish.md)
- [Qurilma holati](../api/live/qurilma-holati.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
