# Dars yozuvini boshqarish

O'qituvchi darsni yozish yoki yozmaslikni tanlaydi. Yozishni server bajaradi, shuning uchun iOS, Android, Mac va Windows'da bir xil ishlaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/lessons/<id>/recording-control/` | dars o'qituvchisi | Holat (quyida) |
| PATCH | `/api/v1/lessons/<id>/recording-control/` | dars o'qituvchisi | `{enabled: bool}` -> holat |
| POST | `/api/v1/live/token/` | `room.token` | `{lesson_id, recording_prompt?: bool}` -> javobda `recording` (holat; o'quvchida `null`) |

## Holat

```json
{"enabled": null, "decided": false, "active": false, "server_recording": true}
```

| Maydon | Ma'nosi |
|---|---|
| `enabled` | O'qituvchi tanlovi: `true`, `false` yoki `null` (hali tanlanmagan) |
| `decided` | `false` bo'lsa so'rash oynasini chiqaring |
| `active` | Yozuv haqiqatan ketyapti ("REC" belgisi shunga qarab) |
| `server_recording` | Server yoza oladi. `false` bo'lsa yozuvni [bo'laklab yuklash](../lessons/yozuv-yuklash.md) orqali qurilma yuboradi |

## Tartib

1. O'qituvchi darsga kiradi: `POST /live/token/ {lesson_id, recording_prompt: true}`.
2. `recording.decided` `false` bo'lsa oyna chiqadi: "Dars yozib olinsinmi?" **Boshlash** -> `PATCH {enabled: true}`, **Keyinroq** -> `PATCH {enabled: false}`.
3. Dars sozlamalarida "Dars yozuvi" tugmasi doim turadi va shu `PATCH` ni chaqiradi.
4. Dars tugaganda alohida so'rov kerak emas: yozuv o'zi yakunlanadi.

## Qoidalar

- `recording_prompt: true` yuborilsa, javob berilguncha yozuv boshlanmaydi. Yuborilmasa yozuv o'zi boshlanadi (eski versiyalar uchun).
- Tanlov dars bo'yicha saqlanadi: o'qituvchi chiqib qayta kirsa yoki boshqa qurilmadan kirsa qayta so'ralmaydi.
- `PATCH` javobida `active` hali `false` bo'lishi mumkin: yozuv odatda bir necha soniyada, ko'pi bilan bir daqiqada boshlanadi. "Yozuv boshlanmoqda" deb ko'rsating va `recording_state` hodisasini kuting.
- Bir daqiqadan keyin ham `active` `false` bo'lsa (`GET` bilan tekshiring), "Yozuv boshlanmadi" deb ayting va qayta urinish tugmasini bering. `PATCH` ni takrorlash xavfsiz, ikkinchi yozuv ochilmaydi.
- To'xtatib qayta boshlansa, qismlar dars tugagach bitta yozuvga ulanadi.
- Hech narsa yozilmagan darsda `GET /lessons/<id>/recording/` `404` qaytaradi.
- Guruhga yuborish tanlovi alohida: `recording-choice/`.

## WebSocket

`ws/board/<lesson_id>/` darsdagi hammaga yuboradi:

```json
{"type": "recording_state", "enabled": true, "active": true}
```

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `enabled` yoki `recording_prompt` bool emas; dars tugagan yoki bekor qilingan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Faqat dars o'qituvchisi |
| 404 | Dars topilmadi |

## Bog'liq hujjatlar

- [Jonli darsga ulanish](darsga-ulanish.md)
- [Dars yozuvini ko'rish](../lessons/yozuvni-korish.md)
- [Doska WebSocket](../../websocket/doska.md)
- [Modul indeksi](README.md)
