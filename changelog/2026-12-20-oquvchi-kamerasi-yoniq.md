# 2026-12-20: o'quvchi darsga kamerasi yoniq kiradi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Yangi maydon: `camera_on_join`

**Endpoint:** `POST /api/v1/live/token/`

**Nima o'zgardi:** o'quvchi tokenida kamera ruxsati endi boshidan bor, so'rov yuborish shart emas. Mikrofon va ekran ulashish avvalgidek
o'qituvchi ruxsati bilan.

**So'rov/javob farqi:** javobga `camera_on_join` qo'shildi, `open_camera` standart `true`:

```json
{ "token": "...", "open_mic": false, "open_camera": true, "camera_on_join": true }
```

`camera_on_join` o'qituvchida doim `false` (u o'zi tanlaydi). O'quvchida `false` bo'ladi, agar o'qituvchi kameralarni yopgan yoki
ota-ona kamerani taqiqlagan bo'lsa.

**Frontend nima qiladi:**

- `camera_on_join: true` bo'lsa xonaga ulangan zahoti `localParticipant.setCameraEnabled(true)` ni chaqiring. Faqat backend maydoni
  kamerani o'zi yoqmaydi.
- Brauzer yoki telefon birinchi safar kamera ruxsatini so'raydi. Rad etilsa yoki kamera bo'lmasa dars baribir ochilsin, "Kamerangizni
  yoqing" eslatmasi chiqsin.
- O'quvchida kamerani o'chirish tugmasi qolsin.
- Ko'p kamera internetni og'irlashtiradi: o'quvchi kamerasini 320x180, 15 kadr/s, simulcast bilan yuboring, ekranda ko'rinmayotgan
  videolarga obuna bo'lmang (`adaptiveStream`, `dynacast`).

## 2. O'qituvchi kameralarni yopishi

**Endpoint:** `PATCH /api/v1/live/lesson/<lesson_id>/media-mode/`

**Nima o'zgardi:** faqat standart qiymat: yangi va hali boshlanmagan darslarda `open_camera: true`.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** "Hammaga kamera ochiq" almashtirgichi dars boshida yoniq ko'rinsin. O'qituvchi o'chirsa,
`{open_camera: false}` yuboring.

## Tegishli hujjatlar

- [Jonli darsga ulanish](../api/live/darsga-ulanish.md)
- [Kamera va mikrofonlarni boshqarish](../api/live/ommaviy-media-boshqaruvi.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
