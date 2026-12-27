# 2026-12-28: dars yozuvini o'qituvchi boshqaradi (iOS, Android, Mac, Windows)

**Holat: main.**

## Endpoint

- `GET, PATCH /api/v1/lessons/<id>/recording-control/` (yangi)
- `POST /api/v1/live/token/`: ixtiyoriy `recording_prompt`, javobda `recording`
- `ws/board/<lesson_id>/`: yangi `recording_state` hodisasi

## Nima o'zgardi

Darsni server yozadi, qurilma faqat o'qituvchi tanlovini yuboradi. Shuning uchun qoida hamma qurilmada bir xil:

1. O'qituvchi darsga kirgach "Dars yozib olinsinmi?" deb so'raladi: **Boshlash** yoki **Keyinroq**.
2. "Keyinroq" desa yozilmaydi. Dars sozlamalaridagi "Dars yozuvi" tugmasidan istalgan payt boshlaydi.
3. Dars davomida to'xtatib, qayta boshlash mumkin. Hamma qism dars tugagach bitta yozuv bo'ladi.

## So'rov/javob farqi

- `POST /live/token/` ga `recording_prompt: true` yuborilsa, tanlovgacha yozuv boshlanmaydi. Yuborilmasa avvalgidek o'zi boshlanadi.
- Token javobida `recording`: `{enabled, decided, active, server_recording}`, o'quvchida `null`.
- Yozuv yoqilmagan darsda yozuv umuman yaratilmaydi: `GET .../recording/` `404` qaytaradi (`failed` emas).

## Frontend nima qiladi

Veb va mobil bir xil:

- Darsga kirishda `recording_prompt: true` yuboring. Oynani ko'rsatmaydigan versiyada **yubormang**, aks holda dars yozilmay qoladi.
- `recording.decided` `false` bo'lsa so'rash oynasini chiqaring, `PATCH {enabled: true | false}` yuboring.
- Dars sozlamalariga "Dars yozuvi" tugmasini qo'shing (faqat o'qituvchida).
- `server_recording: true` bo'lsa qurilmada yozmang: ekran ulashish yoki ekran yozish ruxsatini yozuv uchun so'ramang, bo'lak yuklamang.
- "REC" belgisini `active` bo'yicha ko'rsating.

## Tegishli hujjatlar

- [Dars yozuvini boshqarish](../api/live/dars-yozuvini-boshqarish.md)
- [Jonli darsga ulanish](../api/live/darsga-ulanish.md)
- [Dars yozuvini yuklash](../api/lessons/yozuv-yuklash.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
