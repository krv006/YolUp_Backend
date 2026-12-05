# 2026-12-05: uy vazifasida AI ogohlantirishlari, dars yozuvi e'loni

**Holat: hali main branchga commit qilinmagan va deploy qilinmagan.**

## 1. Topshiriqning `error` maydonida ikki yangi tushuntirish matni

**Endpointlar:** `error` maydoni bo'lgan hamma topshiriq javoblari (`POST /api/v1/homework/assignments/<id>/submit/`, `GET /api/v1/homework/submissions/<id>/`, vazifa javobidagi `my_submission` va boshqalar).

**Nima o'zgardi:** o'qituvchi vazifaga biriktirgan fayl AI tomonidan o'qilmasa (rasm, skanerlangan PDF, `.doc` va shunga o'xshash), `error` da sabab keladi.

| Holat | `error` matni | Topshiriq holati |
|---|---|---|
| Vazifa sharti faqat shu faylda (tavsif, matn va ochiq savollar yo'q). AI'ga yuborilmaydi, qo'lda baholanadi | `Vazifa faylini AI o'qiy olmadi (rasm yoki skanerlangan fayl bo'lishi mumkin) — o'zingiz baholang.` | `status: pending_review`, o'qituvchida `ai_state: failed` |
| Shart boshqa joyda ham yozilgan. AI fayl hisobga olinmay baholaydi | `AI vazifa faylini o'qiy olmadi: baho faylsiz, faqat yozilgan shart bo'yicha qo'yilgan. Tekshirib tasdiqlang.` | `status: pending_review`, o'qituvchida `ai_state: ready` yoki `unscored`, **AI natijasi bor va `error` ham bo'sh emas** |

**Kimga keladi:** o'qituvchi va o'quvchiga; ota-ona javobida `error` bo'sh. O'qituvchi bahoni tasdiqlagandan keyin ham matn saqlanib qolishi mumkin; yangi muvaffaqiyatli AI tekshiruvida tozalanadi. Matnlar hozircha faqat o'zbekcha.

**Frontend nima qiladi:**

- `error` bo'sh bo'lmasa, AI natijasi mavjud bo'lsa ham uni **ogohlantirish** sifatida ko'rsating.
- `error` borligini "AI natijasi yo'q" deb talqin qilmang; natija bor-yo'qligini `ai_state` dan biling.
- Matnlar o'qituvchiga qaratilgan, shuning uchun ogohlantirishni o'qituvchi interfeysida ko'rsatish tavsiya etiladi.

## 2. AI qayta tekshiruvi: o'qib bo'lmaydigan vazifa fayli

**Endpoint:** `POST /api/v1/homework/submissions/<id>/recheck/`

**Nima o'zgardi:** vazifaning yagona mazmuni o'qib bo'lmaydigan fayl bo'lsa, `400` va aniq sabab qaytadi (avval umumiy "AI xizmati hozir javob bermayapti" xabari edi):

```json
{
  "success": false,
  "error": {
    "code": "invalid",
    "message": "Vazifa faylini AI o'qiy olmadi (rasm yoki skanerlangan fayl bo'lishi mumkin) — o'zingiz baholang.",
    "details": { "detail": "Vazifa faylini AI o'qiy olmadi (rasm yoki skanerlangan fayl bo'lishi mumkin) — o'zingiz baholang." }
  }
}
```

**Frontend nima qiladi:** `error.message` ni o'qituvchiga ko'rsating.

## 3. "Dars yozuvi tayyor" chat e'loni qayta uriniladi

**Nima o'zgardi:** yozuv tayyor bo'lganda chatga yuboriladigan e'lon muvaffaqiyatsiz bo'lsa, avtomatik qayta uriniladi (24 soatgacha). Shuning uchun e'lon bir necha daqiqa kechroq paydo bo'lishi mumkin.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** hech narsa.

## Tegishli hujjatlar

- [Topshiriq natijasi](../api/homework/topshiriqlar.md)
- [AI tekshiruv](../api/homework/ai-tekshiruv.md)
- [Yozuvni ko'rish](../api/lessons/yozuvni-korish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
