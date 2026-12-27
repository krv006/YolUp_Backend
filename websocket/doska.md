# Doska WebSocket

Manzil: `wss://<API_DOMENI>/ws/board/<lesson_id>/?token=<access>`. Yo'nalish: ikki tomonlama. Ulanish qoidalari: [ulanish.md](ulanish.md).

Jonli darsdagi media ruxsati va diqqat hodisalari ham shu kanalda keladi.

## Mijozdan serverga

```json
{ "type": "stroke", "sheet": 0, "stroke": { } }
{ "type": "update", "sheet": 0, "stroke_id": "...", "changes": { }, "move": [0, 0] }
```

Ruxsat va tekshiruv REST (`stroke/`) bilan bir xil.

## Serverdan mijozga

| `type` | Maydonlar |
|---|---|
| `stroke` | `sheet, stroke` |
| `stroke_updated` | `sheet, stroke` (id bo'yicha to'liq almashtiring) |
| `erase` | `sheet, stroke_ids, by, reason` |
| `board_replace` | `sheet, stroke_id, pieces`: `stroke_id` ni olib tashlab, o'rniga `pieces` ni qo'ying ([qisman o'chirish](../api/board/qisman-ochirish.md)) |
| `sheet` | `index, title` (yangi sahifa) |
| `sheet_renamed` | `index, title` |
| `current_sheet` | `sheet` |
| `attention` | `check {id, due_at}`; faqat shu o'quvchiga ("Siz shu yerdamisiz?") |
| `focus` | `student_id, name, kind` |
| `board_granted`, `board_revoked` | `student_id` |
| `mic_request` | `student_id, name` |
| `mic_granted`, `mic_denied`, `mic_revoked`, `mic_request_cancelled` | `student_id` |
| `camera_request` | `student_id, name` |
| `camera_granted`, `camera_denied`, `camera_revoked`, `camera_request_cancelled` | `student_id` |
| `screen_revoked` | `student_id` |
| `screen_access` | `access {...}`; faqat so'ragan o'qituvchi va shu o'quvchiga ([ekran so'rash](../api/live/ekran-sorash.md)) |
| `media_mode` | `open_mic, open_camera` |
| `recording_state` | `enabled, active`: dars yozuvi ([hujjat](../api/live/dars-yozuvini-boshqarish.md)) |
| `error` | `detail`; faqat yuboruvchiga |

## Yopilish (2026-12-22)

| Kod | Ma'nosi | Ilova nima qiladi |
|---|---|---|
| `4401` | token yaroqsiz | tokenni yangilab qayta ulanadi |
| `4403` | darsga a'zo emas | qayta ulanmaydi |
| `4409` | dars hali boshlanmagan yoki bekor qilingan (o'quvchi) | qayta ulanmaydi, "Dars hali boshlanmagan" ko'rsatadi va dars jonli bo'lganda ulanadi |

O'quvchi guruhdan chiqarilsa yoki darsdan chetlatilsa ochiq ulanish `4403` bilan yopiladi. Qayta ulanmang.

## Bog'liq hujjatlar

- [Doska REST hujjatlari](../api/board/README.md)
- [Mikrofon, kamera va ekran ruxsati](../api/live/media-sorovlari.md)
- [Diqqat nazorati](../api/live/diqqat-nazorati.md)
- [WebSocket indeksi](README.md)
