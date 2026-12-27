# Dars yozuvini yuklash

O'qituvchining brauzeri yoki mobil ilovasi video va audioni bo'lak-bo'lak yuklaydi va yozuvni chatga yuborish tanlovini saqlaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/lessons/<id>/recording/video/` | dars o'qituvchisi | multipart `chunk, started_at?, session?, index?` -> `204` |
| POST | `/api/v1/lessons/<id>/recording/video/finalize/` | dars o'qituvchisi | `204` |
| POST | `/api/v1/lessons/<id>/recording/audio/` | dars o'qituvchisi | multipart `chunk, started_at?, session?, index?` -> `204` |
| POST | `/api/v1/lessons/<id>/recording/audio/finalize/` | dars o'qituvchisi | `204` |
| GET, PATCH | `/api/v1/lessons/<id>/recording-choice/` | dars o'qituvchisi | PATCH `{post_recording: bool}`. Javob `{post_recording: true \| false \| null, decided}` (`null`: hali tanlanmagan) |

## Server yozuvi (2026-12-24)

Server tomonda yozish yoqilgan bo'lsa jonli darsni server o'zi yozadi: dars qaysi qurilmadan o'tkazilganidan qat'i nazar yozuv chiqadi.
Shu bo'limdagi bo'lak yuklash zaxira bo'lib qoladi: server yozuvi chiqmasa shu bo'laklar birlashtiriladi.
Batafsil: [changelog](../../changelog/2026-12-24-server-dars-yozuvi.md).

O'qituvchi yozuvni boshlashi va to'xtatishi: [dars-yozuvini-boshqarish.md](../live/dars-yozuvini-boshqarish.md).

## Yakunlash qoidasi (2026-12-19)

- `finalize` dars davomida yuborilsa ham yozuv yopilmaydi. Video va ovoz dars tugagach (`finish`) bitta faylga birlashtiriladi.
- Ekran ulashish to'xtab, qayta yoqilsa, yangi `session` bilan (`index` 0 dan) yuklashda davom eting. Hammasi bitta yozuvga tushadi.
- Oxirgi sessiya tugagach ikkala `finalize` ni yana yuboring.
- **"REC" belgisi (2026-12-24):** yozishni to'xtatganda darhol yuklangan har tur uchun `finalize` yuboring: belgi (`recording_active`) shu zahoti o'chadi. Navbatda qolgan bo'laklar yetib borgach `finalize` ni yana yuboring.
- `finalize` dan keyin yozishni davom ettirsangiz **yangi** `session` oching. Eski sessiya bo'lagi belgini qayta yoqmaydi.

## Formatlar: brauzer va mobil ilova (2026-12-22)

| Mijoz | Video | Ovoz |
|---|---|---|
| Brauzer | WebM | WebM |
| Android, iOS | MP4 (H.264 yoki HEVC), MKV | M4A / MP4 (AAC) |

Format fayl mazmunidan aniqlanadi, alohida maydon yuborilmaydi. Brauzerda boshlanib telefonda davom etgan dars ham bitta yozuv bo'ladi.

## Mobil ilova uchun tartib

1. Yozish boshlanganda yangi `session` (masalan UUID) oching, `index` ni 0 dan boshlang, `started_at` ga shu sessiya boshlangan vaqtni yozing.
2. Bo'laklarni tartib bilan yuboring. Ikki usul ham qabul qilinadi:
   - bitta fayl bayt qismlarga bo'lib yuboriladi;
   - yozgich har N soniyada to'xtab qayta yoqiladi va har bo'lak mustaqil, tugallangan MP4 bo'ladi. **Shu usul tavsiya etiladi:** ilova yopilib qolsa ham avvalgi bo'laklar yo'qolmaydi.
3. MP4 fayl yozgich to'xtatilgandan keyin yuborilsin. Tugallanmagan MP4 (yozgich to'xtatilmagan) ochilmaydi va yozuvning shu qismi yo'qoladi.
4. Ekran va ovoz bitta MP4 da bo'lsa, uni faqat `recording/video/` ga yuboring: ovozi saqlanadi, `recording/audio/` shart emas.
5. Tarmoq uzilsa o'sha bo'lakni **o'sha** `session` va `index` bilan qayta yuboring: takror bo'lak yozilmaydi, javob baribir `204`.
6. Yozish tugagach yuklangan har tur uchun `finalize` yuboring.

Bitta bo'lak: video 50 MB, ovoz 10 MB gacha. Telefon burilib kadr o'lchami o'zgarsa ham yozuv bitta bo'ladi.

Tekshirish: dars tugagach `GET recording/` da `ready: true` va `stream_url` keladi ([ko'rish](yozuvni-korish.md)).

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Bo'lak yuborilmagan yoki hajmi chegaradan katta; dars jonli emas yoki tugaganiga ancha bo'lgan; dars yozuvining umumiy hajm chegarasi tugagan; yakunlashda hech narsa yuklanmagan; `post_recording` bool emas |
| 507 `insufficient_storage` | Serverda yozuv uchun joy qolmagan: yuklashni to'xtatib, o'qituvchiga xabar ko'rsating |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Faqat dars o'qituvchisi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
